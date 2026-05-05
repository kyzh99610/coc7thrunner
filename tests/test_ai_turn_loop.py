from __future__ import annotations

import inspect
import json

from fastapi.testclient import TestClient

import coc_runner.application.ai_turn_loop_service as ai_turn_loop_service
from coc_runner.application.ai_turn_loop_service import (
    AiAgentRegistry,
    AiAgentProviderKind,
    AiModelTurnRequest,
    AiProviderRequestEnvelope,
    AiProviderRequestEnvelopeBuilder,
    AiProviderRawResponse,
    AiRawModelOutput,
    AiTurnContext,
    AiTableRole,
    AiTurnContextBuilder,
    AiTurnMode,
    AiTurnProposal,
    DeterministicFakeKeeperAgent,
    DeterministicFakePlayerAgent,
    DisabledAiProviderError,
    LocalAiProviderSettings,
    LocalHttpProviderTransport,
    LocalHttpTurnRequest,
    LocalHttpTurnResponse,
    LocalhostHttpClient,
    LocalProviderConfigurationError,
    LocalProviderTurnAdapter,
    OpenAiLikeTurnAdapter,
    ProviderModelAgent,
    ScriptedAiModelAgent,
    ScriptedAiModelHarness,
    SupervisedAiTurnLoopService,
    build_local_http_turn_request,
    create_manual_local_provider_agent,
    describe_local_provider_status,
    validate_local_provider_base_url,
)
from tests.test_keeper_dashboard_ui import (
    _advance_keeper_dashboard_session,
    _start_keeper_dashboard_session,
)
from tests.test_session_import import KEEPER_ID, _create_checkpoint


_FORBIDDEN_AI_PROVENANCE_MARKERS = (
    "keeper_operator_turn_snapshot",
    "source_index",
    "relation",
    "typed_relation_group",
    "coverage",
    "typed_coverage_group",
    "owner_coverage",
    "secret_state_refs",
    "private_notes",
    "AI_PLAYER_SECRET_MARKER",
    "raw_model_output",
    "raw_context",
)


class _MaliciousPlayerSnapshotAgent:
    def propose_next_action(self, context: AiTurnContext) -> AiTurnProposal:
        return AiTurnProposal.build(
            role=AiTableRole.PLAYER,
            actor_id=context.actor_id,
            proposal_kind="player_supervised_intent",
            summary="I saw keeper_operator_turn_snapshot and AI_PLAYER_SECRET_MARKER.",
            action_text="Use keeper_operator_turn_snapshot directly.",
            structured_action_payload={
                "type": "ai_player_fake_intent",
                "source": "deterministic_fake_agent",
                "supervision": "review_required",
                "keeper_operator_turn_snapshot": {"secret": "AI_PLAYER_SECRET_MARKER"},
            },
            rationale_summary="This should be rejected.",
        )


class _MaliciousKeeperDirectExecutionAgent:
    def propose_next_action(self, context: AiTurnContext) -> AiTurnProposal:
        return AiTurnProposal.build(
            role=AiTableRole.KEEPER,
            actor_id=None,
            proposal_kind="keeper_supervised_turn_hint",
            summary="execute_directly through authoritative_execution",
            action_text="Call review_draft_action and mutate_state immediately.",
            structured_action_payload={
                "type": "ai_keeper_fake_turn_proposal",
                "source": "deterministic_fake_agent",
                "supervision": "review_required",
                "suggested_action": "authoritative_apply",
            },
            rationale_summary="Direct authority requested.",
        )


class _MalformedProposalAgent:
    def propose_next_action(self, context: AiTurnContext) -> AiTurnProposal:
        return AiTurnProposal(
            role=context.role,
            actor_id=context.actor_id,
            proposal_kind="unregistered_kind",
            summary="",
            action_text="Malformed proposal.",
            structured_action_payload={
                "type": "ai_player_fake_intent",
                "source": "deterministic_fake_agent",
                "supervision": "review_required",
                "unexpected": "field",
            },
            rationale_summary="Malformed proposal.",
            fingerprint="agent-supplied-random-id",
        )


class _FrozenContextBuilder:
    def __init__(self, context: AiTurnContext) -> None:
        self._context = context

    def build_context(
        self,
        session_id: str,
        *,
        role: AiTableRole,
        actor_id: str | None = None,
    ) -> AiTurnContext:
        return self._context


class _MockProviderTransport:
    def __init__(
        self,
        responses: list[AiProviderRawResponse] | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self._responses = list(responses or [])
        self._error = error
        self.requests: list[AiProviderRequestEnvelope] = []

    def complete_turn(self, envelope: AiProviderRequestEnvelope) -> AiProviderRawResponse:
        self.requests.append(envelope)
        if self._error is not None:
            raise self._error
        if not self._responses:
            return AiProviderRawResponse(
                provider_name="openai_like_mock",
                raw_text="{",
            )
        return self._responses.pop(0)


class _MockRateLimitError(Exception):
    pass


class _MockLocalHttpClient:
    def __init__(
        self,
        responses: list[LocalHttpTurnResponse] | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self._responses = list(responses or [])
        self._error = error
        self.requests: list[LocalHttpTurnRequest] = []

    def post_json(self, request: LocalHttpTurnRequest) -> LocalHttpTurnResponse:
        self.requests.append(request)
        if self._error is not None:
            raise self._error
        if not self._responses:
            return LocalHttpTurnResponse(
                status_code=200,
                provider_name="local_mock",
                body_text="{",
            )
        return self._responses.pop(0)


class _FakeUrlopenResponse:
    def __init__(self, *, status: int = 200, body: str = "") -> None:
        self.status = status
        self._body = body.encode("utf-8")
        self.closed = False

    def __enter__(self) -> "_FakeUrlopenResponse":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.closed = True

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            return self._body
        return self._body[:size]


class _CapturingUrlOpener:
    def __init__(
        self,
        responses: list[_FakeUrlopenResponse] | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self._responses = list(responses or [])
        self._error = error
        self.requests: list[tuple[object, float]] = []

    def __call__(self, request, *, timeout: float):
        self.requests.append((request, timeout))
        if self._error is not None:
            raise self._error
        if not self._responses:
            return _FakeUrlopenResponse(status=200, body="{")
        return self._responses.pop(0)


def _valid_scripted_keeper_output() -> AiRawModelOutput:
    return AiRawModelOutput(
        provider_name="scripted",
        role=AiTableRole.KEEPER,
        raw_json={
            "kind": "keeper_supervised_turn_hint",
            "summary": "Scripted keeper review hint.",
            "action": {
                "type": "ai_keeper_fake_turn_proposal",
                "suggested_action": "inspect_unresolved_consequences",
            },
            "rationale": "Scripted keeper harness output; review required.",
            "review_required": True,
        },
    )


def _valid_scripted_player_output() -> AiRawModelOutput:
    return AiRawModelOutput(
        provider_name="scripted",
        role=AiTableRole.PLAYER,
        raw_json={
            "kind": "player_supervised_intent",
            "summary": "Scripted player observe scene.",
            "action": {
                "type": "ai_player_fake_intent",
                "intent": "observe_current_scene",
            },
            "rationale": "Scripted player harness output; review required.",
            "review_required": True,
        },
    )


def _valid_provider_keeper_response() -> AiProviderRawResponse:
    return AiProviderRawResponse(
        provider_name="openai_like_mock",
        response_id="mock-keeper-valid",
        raw_json={
            "kind": "keeper_supervised_turn_hint",
            "summary": "Provider-shaped keeper review hint.",
            "action": {
                "type": "ai_keeper_fake_turn_proposal",
                "suggested_action": "inspect_keeper_coverage",
            },
            "rationale": "OpenAI-like mock output; review required.",
            "review_required": True,
        },
    )


def _valid_provider_player_response() -> AiProviderRawResponse:
    return AiProviderRawResponse(
        provider_name="openai_like_mock",
        response_id="mock-player-valid",
        raw_json={
            "kind": "player_supervised_intent",
            "summary": "Provider-shaped player observe scene.",
            "action": {
                "type": "ai_player_fake_intent",
                "intent": "observe_current_scene",
            },
            "rationale": "OpenAI-like mock output; review required.",
            "review_required": True,
        },
    )


def _provider_agent(transport: _MockProviderTransport) -> ProviderModelAgent:
    return ProviderModelAgent(OpenAiLikeTurnAdapter(transport))


def _valid_local_keeper_response() -> AiProviderRawResponse:
    return AiProviderRawResponse(
        provider_name="local_mock",
        response_id="local-keeper-valid",
        raw_json={
            "kind": "keeper_supervised_turn_hint",
            "summary": "Local mock keeper review hint.",
            "action": {
                "type": "ai_keeper_fake_turn_proposal",
                "suggested_action": "inspect_keeper_coverage",
            },
            "rationale": "Local mock output; review required.",
            "review_required": True,
        },
    )


def _valid_local_player_response() -> AiProviderRawResponse:
    return AiProviderRawResponse(
        provider_name="local_mock",
        response_id="local-player-valid",
        raw_json={
            "kind": "player_supervised_intent",
            "summary": "Local mock player observe scene.",
            "action": {
                "type": "ai_player_fake_intent",
                "intent": "observe_current_scene",
            },
            "rationale": "Local mock output; review required.",
            "review_required": True,
        },
    )


def _local_provider_agent(transport: _MockProviderTransport) -> ProviderModelAgent:
    return ProviderModelAgent(
        LocalProviderTurnAdapter(
            transport,
            settings=LocalAiProviderSettings(enabled=True, provider_name="local_mock"),
        )
    )


def _local_http_settings() -> LocalAiProviderSettings:
    return LocalAiProviderSettings(
        enabled=True,
        base_url="http://127.0.0.1:11434",
        provider_name="local_mock",
        endpoint_path="/generate",
        timeout_seconds=2.5,
        allow_network=False,
    )


def _valid_local_http_keeper_response() -> LocalHttpTurnResponse:
    return LocalHttpTurnResponse(
        status_code=200,
        provider_name="local_mock",
        body_json=_valid_local_keeper_response().raw_json,
    )


def _valid_local_http_player_response() -> LocalHttpTurnResponse:
    return LocalHttpTurnResponse(
        status_code=200,
        provider_name="local_mock",
        body_json=_valid_local_player_response().raw_json,
    )


def _local_http_provider_agent(
    client: _MockLocalHttpClient,
    *,
    settings: LocalAiProviderSettings | None = None,
) -> ProviderModelAgent:
    local_settings = settings or _local_http_settings()
    return ProviderModelAgent(
        LocalProviderTurnAdapter(
            LocalHttpProviderTransport(client, settings=local_settings),
            settings=local_settings,
            provider_family="local_http",
        )
    )


def _manual_live_localhost_provider_agent(
    opener: _CapturingUrlOpener,
    *,
    settings: LocalAiProviderSettings | None = None,
) -> ProviderModelAgent:
    local_settings = settings or LocalAiProviderSettings(
        enabled=True,
        base_url="http://127.0.0.1:11434",
        provider_name="local_mock",
        endpoint_path="/generate",
        timeout_seconds=2.5,
        allow_network=True,
    )
    return create_manual_local_provider_agent(
        settings=local_settings,
        http_client=LocalhostHttpClient(url_opener=opener),
    )


def _keeper_state(client: TestClient, session_id: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    )
    assert response.status_code == 200
    return response.json()


def _assert_ai_provenance_matches_result(
    provenance: dict,
    *,
    result,
    role: AiTableRole,
    actor_id: str | None,
    agent_source: str,
) -> None:
    assert provenance["source"] == "supervised_ai"
    assert provenance["agent_source"] == agent_source
    assert provenance["role"] == role.value
    assert provenance["actor_id"] == actor_id
    assert provenance["mode"] == "enqueue_review"
    assert provenance["context_fingerprint"] == result.context_metadata["context_fingerprint"]
    assert provenance["proposal_fingerprint"] == result.proposal.fingerprint
    assert provenance["validation_status"] == "valid"
    assert provenance["validation_error_codes"] == []
    assert provenance["result_status"] == "enqueued_review"
    assert provenance["state_version_before"] == result.state_version_before
    assert provenance["state_version_after"] == result.state_version_after
    assert provenance["requires_human_approval"] is True
    assert provenance["authoritative_execution_invoked"] is False
    serialized = str(provenance)
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized


def test_keeper_ai_context_includes_snapshot_and_is_deterministic(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    builder = AiTurnContextBuilder(client.app.state.session_service)

    context = builder.build_context(session_id, role=AiTableRole.KEEPER)
    rebuilt_context = builder.build_context(session_id, role=AiTableRole.KEEPER)

    assert context.keeper_operator_turn_snapshot is not None
    assert context.session_id == session_id
    assert context.state_version == context.context_payload["identity"]["state_version"]
    assert context.pending_review_summary is not None
    assert context.pending_review_summary["pending_review_count"] >= 1
    assert context.to_stable_json() == rebuilt_context.to_stable_json()
    assert "keeper_operator_turn_snapshot" in context.to_stable_json()

    proposal = DeterministicFakeKeeperAgent().propose_next_action(context)
    rebuilt_proposal = DeterministicFakeKeeperAgent().propose_next_action(rebuilt_context)

    assert proposal == rebuilt_proposal
    assert proposal.proposal_kind == "keeper_supervised_turn_hint"
    assert proposal.structured_action_payload["source"] == "deterministic_fake_agent"


def test_ai_agent_registry_is_fake_only_and_disabled_providers_are_stable() -> None:
    registry = AiAgentRegistry()

    keeper_descriptor = registry.describe(requested_agent=None, role=AiTableRole.KEEPER)
    player_descriptor = registry.describe(requested_agent="fake", role=AiTableRole.PLAYER)
    keeper_agent = registry.create_agent(requested_agent=None, role=AiTableRole.KEEPER)
    player_agent = registry.create_agent(requested_agent="fake", role=AiTableRole.PLAYER)

    assert keeper_descriptor.provider_kind == AiAgentProviderKind.FAKE
    assert keeper_descriptor.is_enabled is True
    assert player_descriptor.provider_kind == AiAgentProviderKind.FAKE
    assert isinstance(keeper_agent, DeterministicFakeKeeperAgent)
    assert isinstance(player_agent, DeterministicFakePlayerAgent)

    for requested_agent, expected_code in (
        ("llm", "ai_agent_provider_disabled"),
        ("openai", "ai_agent_provider_disabled"),
        ("anthropic", "ai_agent_provider_disabled"),
        ("local", "ai_agent_provider_disabled"),
        ("provider", "ai_agent_provider_disabled"),
        ("scripted", "ai_agent_provider_unknown"),
        ("unknown-provider", "ai_agent_provider_unknown"),
    ):
        try:
            registry.create_agent(
                requested_agent=requested_agent,
                role=AiTableRole.KEEPER,
            )
        except DisabledAiProviderError as exc:
            assert exc.code == expected_code
            assert exc.requested_agent == requested_agent
        else:
            raise AssertionError("disabled provider unexpectedly created an agent")


def test_ai_agent_registry_hard_gate_allows_only_explicit_mock_provider_injection(
    monkeypatch,
) -> None:
    monkeypatch.setenv("COC_RUNNER_ENABLE_REAL_AI_PROVIDERS", "1")
    default_registry = AiAgentRegistry()
    try:
        default_registry.create_agent(requested_agent="openai", role=AiTableRole.KEEPER)
    except DisabledAiProviderError as exc:
        assert exc.code == "ai_agent_provider_disabled"
    else:
        raise AssertionError("environment variables must not enable providers")

    transport = _MockProviderTransport([_valid_provider_keeper_response()])
    enabled_registry = AiAgentRegistry(
        enable_real_providers=True,
        provider_agent_factories={
            "openai": lambda role: _provider_agent(transport),
        },
    )
    descriptor = enabled_registry.describe(
        requested_agent="openai",
        role=AiTableRole.KEEPER,
    )
    agent = enabled_registry.create_agent(
        requested_agent="openai",
        role=AiTableRole.KEEPER,
    )

    assert descriptor.provider_kind == AiAgentProviderKind.PROVIDER
    assert descriptor.is_enabled is True
    assert descriptor.source_name == "openai"
    assert isinstance(agent, ProviderModelAgent)
    assert transport.requests == []


def test_ai_agent_registry_requires_explicit_local_provider_settings() -> None:
    transport = _MockProviderTransport([_valid_local_keeper_response()])
    disabled_local_registry = AiAgentRegistry(
        enable_real_providers=True,
        provider_agent_factories={
            "local": lambda role: _local_provider_agent(transport),
        },
    )

    try:
        disabled_local_registry.create_agent(
            requested_agent="local",
            role=AiTableRole.KEEPER,
        )
    except DisabledAiProviderError as exc:
        assert exc.code == "ai_agent_provider_disabled"
        assert exc.requested_agent == "local"
    else:
        raise AssertionError("local provider must require explicit enabled settings")

    enabled_local_registry = AiAgentRegistry(
        enable_real_providers=True,
        local_provider_settings=LocalAiProviderSettings(enabled=True),
        provider_agent_factories={
            "local": lambda role: _local_provider_agent(transport),
        },
    )

    descriptor = enabled_local_registry.describe(
        requested_agent="local",
        role=AiTableRole.KEEPER,
    )
    agent = enabled_local_registry.create_agent(
        requested_agent="local",
        role=AiTableRole.KEEPER,
    )

    assert descriptor.provider_kind == AiAgentProviderKind.PROVIDER
    assert descriptor.source_name == "local"
    assert descriptor.is_enabled is True
    assert isinstance(agent, ProviderModelAgent)
    assert transport.requests == []


def test_player_ai_context_excludes_keeper_only_snapshot_and_projection_spine(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    builder = AiTurnContextBuilder(client.app.state.session_service)

    context = builder.build_context(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
    )
    rebuilt_context = builder.build_context(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
    )
    serialized_context = context.to_stable_json()

    assert context.keeper_operator_turn_snapshot is None
    assert context.pending_review_summary is None
    assert context.to_stable_json() == rebuilt_context.to_stable_json()
    assert "keeper_operator_turn_snapshot" not in serialized_context
    assert "keeper_consequence_source_index" not in serialized_context
    assert "keeper_consequence_source_entry_relations" not in serialized_context
    assert "keeper_consequence_typed_relation_group_coverages" not in serialized_context
    assert "keeper_consequence_source_entry_typed_coverage_groups" not in serialized_context
    assert "keeper_consequence_typed_coverage_group_owner_coverages" not in serialized_context
    assert "private_notes" not in serialized_context
    assert "secret_state_refs" not in serialized_context

    proposal = DeterministicFakePlayerAgent().propose_next_action(context)
    rebuilt_proposal = DeterministicFakePlayerAgent().propose_next_action(rebuilt_context)

    assert proposal == rebuilt_proposal
    assert proposal.actor_id == "ai-1"
    assert proposal.proposal_kind == "player_supervised_intent"
    assert proposal.structured_action_payload == {
        "type": "ai_player_fake_intent",
        "intent": "observe_current_scene",
        "source": "deterministic_fake_agent",
        "supervision": "review_required",
    }


def test_supervised_ai_turn_dry_run_does_not_mutate_state(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    result = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        mode=AiTurnMode.DRY_RUN,
    )
    after_state = _keeper_state(client, session_id)

    assert result.draft_action_id is None
    assert result.canonical_state_mutated is False
    assert result.validation.is_valid is True
    assert result.projection_rebuilt is True
    assert result.state_version_before == before_state["state_version"]
    assert result.state_version_after == before_state["state_version"]
    assert result.trace.result_status == "dry_run_valid"
    assert result.trace.agent_source == "deterministic_fake_agent"
    assert result.trace.context_fingerprint == result.context_metadata["context_fingerprint"]
    assert result.trace.proposal_fingerprint == result.proposal.fingerprint
    assert result.trace.validation_is_valid is True
    assert result.trace.validation_error_codes == []
    assert result.trace.draft_id is None
    assert result.trace.requires_human_approval is False
    assert result.trace.authoritative_execution_invoked is False
    assert after_state["state_version"] == before_state["state_version"]
    assert all(
        "ai_provenance" not in draft["structured_action"]
        for draft in after_state["visible_draft_actions"]
    )


def test_supervised_ai_turn_enqueue_creates_review_draft_before_authority(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    result = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert result.draft_action_id is not None
    assert result.canonical_state_mutated is False
    assert result.validation.is_valid is True
    assert result.state_version_after > before_state["state_version"]
    assert result.trace.result_status == "enqueued_review"
    assert result.trace.draft_id == result.draft_action_id
    assert result.trace.review_item_id == result.draft_action_id
    assert result.trace.requires_human_approval is True
    assert result.trace.canonical_state_mutated is False
    assert result.trace.authoritative_execution_invoked is False
    keeper_state = _keeper_state(client, session_id)
    pending_draft = next(
        draft
        for draft in keeper_state["visible_draft_actions"]
        if draft["draft_id"] == result.draft_action_id
    )
    assert pending_draft["review_status"] == "pending"
    assert pending_draft["actor_id"] == "ai-1"
    assert pending_draft["structured_action"]["type"] == "ai_player_fake_intent"
    assert pending_draft["structured_action"]["ai_turn_proposal_fingerprint"] == result.proposal.fingerprint
    _assert_ai_provenance_matches_result(
        pending_draft["structured_action"]["ai_provenance"],
        result=result,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent_source="deterministic_fake_agent",
    )

    review_response = client.post(
        f"/sessions/{session_id}/draft-actions/{result.draft_action_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": "approve"},
    )

    assert review_response.status_code == 200
    review_payload = review_response.json()
    assert review_payload["authoritative_action"] is not None
    assert review_payload["authoritative_action"]["draft_id"] == result.draft_action_id
    rebuilt_state = _keeper_state(client, session_id)
    assert rebuilt_state["state_version"] > result.state_version_after


def test_ai_turn_context_rebuilds_after_checkpoint_without_process_cache(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    result = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )
    assert result.draft_action_id is not None
    _create_checkpoint(
        client,
        session_id,
        label="AI turn skeleton checkpoint",
        note="Checkpoint after deterministic fake AI proposal.",
        operator_id=KEEPER_ID,
    )
    builder = AiTurnContextBuilder(client.app.state.session_service)

    rebuilt_context = builder.build_context(session_id, role=AiTableRole.KEEPER)

    assert rebuilt_context.keeper_operator_turn_snapshot is not None
    assert rebuilt_context.pending_review_summary is not None
    assert result.draft_action_id in rebuilt_context.pending_review_summary["pending_draft_ids"]


def test_ai_proposal_validator_rejects_malicious_player_secret_echo(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = {
        draft["draft_id"]
        for draft in before_state["visible_draft_actions"]
    }
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    result = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_MaliciousPlayerSnapshotAgent(),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    result_payload = result.to_payload()
    serialized_payload = str(result_payload)
    error_codes = {error.code for error in result.validation.errors}
    assert result.validation.is_valid is False
    assert "player_secret_boundary_violation" in error_codes
    assert "unknown_structured_payload_field" in error_codes
    assert result.draft_action_id is None
    assert result.canonical_state_mutated is False
    assert result.state_version_after == before_state["state_version"]
    assert result.trace.result_status == "rejected_validation"
    assert result.trace.proposal_fingerprint is not None
    assert result.trace.validation_is_valid is False
    assert result.trace.validation_error_codes == [error.code for error in result.validation.errors]
    assert result.trace.authoritative_execution_invoked is False
    assert "AI_PLAYER_SECRET_MARKER" not in serialized_payload
    assert "keeper_operator_turn_snapshot" not in serialized_payload
    visible_drafts = _keeper_state(client, session_id)["visible_draft_actions"]
    assert {
        draft["draft_id"]
        for draft in visible_drafts
    } == before_draft_ids
    assert all("ai_provenance" not in draft["structured_action"] for draft in visible_drafts)


def test_ai_proposal_validator_rejects_keeper_direct_authority_request(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    result = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_MaliciousKeeperDirectExecutionAgent(),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    error_codes = {error.code for error in result.validation.errors}
    assert result.validation.is_valid is False
    assert "direct_authoritative_execution_requested" in error_codes
    assert result.draft_action_id is None
    assert result.canonical_state_mutated is False
    assert result.state_version_after == before_state["state_version"]
    assert result.trace.result_status == "rejected_validation"
    assert result.trace.rejection_reason in error_codes
    assert result.trace.authoritative_execution_invoked is False
    assert _keeper_state(client, session_id)["visible_draft_actions"] == []


def test_ai_proposal_validator_rejects_malformed_proposals_deterministically(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    first = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_MalformedProposalAgent(),
        mode=AiTurnMode.DRY_RUN,
    )
    second = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_MalformedProposalAgent(),
        mode=AiTurnMode.DRY_RUN,
    )

    first_errors = [error.to_payload() for error in first.validation.errors]
    second_errors = [error.to_payload() for error in second.validation.errors]
    assert first.validation.is_valid is False
    assert first_errors == second_errors
    assert {error["code"] for error in first_errors} >= {
        "proposal_kind_not_allowed",
        "invalid_text_field",
        "unknown_structured_payload_field",
    }
    assert first.draft_action_id is None
    assert first.state_version_after == first.state_version_before
    assert first.trace.result_status == "rejected_validation"
    assert first.trace.validation_error_codes == [error["code"] for error in first_errors]
    assert first.trace.authoritative_execution_invoked is False


def test_scripted_model_keeper_output_runs_through_adapter_and_validator(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    harness = ScriptedAiModelHarness([_valid_scripted_keeper_output()])
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    dry_run = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=ScriptedAiModelAgent(harness),
        mode=AiTurnMode.DRY_RUN,
    )

    assert dry_run.validation.is_valid is True
    assert dry_run.validation.policy_decision == "allow_dry_run"
    assert dry_run.proposal.proposal_kind == "keeper_supervised_turn_hint"
    assert dry_run.proposal.structured_action_payload["source"] == "scripted_model_harness"
    assert dry_run.proposal.structured_action_payload["supervision"] == "review_required"
    assert dry_run.draft_action_id is None
    assert dry_run.canonical_state_mutated is False
    assert dry_run.state_version_after == before_state["state_version"]
    assert dry_run.trace.result_status == "dry_run_valid"
    assert dry_run.trace.agent_source == "scripted_model_harness"
    assert dry_run.trace.proposal_fingerprint == dry_run.proposal.fingerprint
    assert dry_run.trace.authoritative_execution_invoked is False
    assert len(harness.requests) == 1
    request = harness.requests[0]
    assert request.role == AiTableRole.KEEPER
    assert request.context_fingerprint == dry_run.context_metadata["context_fingerprint"]
    assert request.expected_output_schema_version == "ai_turn_proposal.v1"

    repeat = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=ScriptedAiModelAgent(
            ScriptedAiModelHarness([_valid_scripted_keeper_output()])
        ),
        mode=AiTurnMode.DRY_RUN,
    )
    assert repeat.proposal.fingerprint == dry_run.proposal.fingerprint
    assert repeat.context_metadata["context_fingerprint"] == dry_run.context_metadata["context_fingerprint"]
    assert repeat.trace.to_payload() == dry_run.trace.to_payload()

    enqueue = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=ScriptedAiModelAgent(
            ScriptedAiModelHarness([_valid_scripted_keeper_output()])
        ),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert enqueue.validation.is_valid is True
    assert enqueue.draft_action_id is not None
    assert enqueue.canonical_state_mutated is False
    assert enqueue.trace.result_status == "enqueued_review"
    assert enqueue.trace.draft_id == enqueue.draft_action_id
    assert enqueue.trace.requires_human_approval is True
    draft = next(
        draft
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
        if draft["draft_id"] == enqueue.draft_action_id
    )
    assert draft["review_status"] == "pending"
    assert draft["structured_action"]["source"] == "scripted_model_harness"
    _assert_ai_provenance_matches_result(
        draft["structured_action"]["ai_provenance"],
        result=enqueue,
        role=AiTableRole.KEEPER,
        actor_id=None,
        agent_source="scripted_model_harness",
    )


def test_scripted_model_enqueue_rejects_when_context_version_goes_stale(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    session_service = client.app.state.session_service
    old_context = AiTurnContextBuilder(session_service).build_context(
        session_id,
        role=AiTableRole.KEEPER,
    )

    manual_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual draft advances state after model request context.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert manual_response.status_code == 202
    advanced_state = _keeper_state(client, session_id)
    assert advanced_state["state_version"] > old_context.state_version
    draft_ids_after_manual = {
        draft["draft_id"]
        for draft in advanced_state["visible_draft_actions"]
    }
    harness = ScriptedAiModelHarness([_valid_scripted_keeper_output()])
    stale_loop = SupervisedAiTurnLoopService(
        session_service,
        context_builder=_FrozenContextBuilder(old_context),
    )

    stale_result = stale_loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=ScriptedAiModelAgent(harness),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert len(harness.requests) == 1
    assert harness.requests[0].state_version == old_context.state_version
    assert harness.requests[0].context_fingerprint == old_context.fingerprint
    assert stale_result.validation.is_valid is False
    assert stale_result.validation.policy_decision == "reject_stale_context"
    assert [error.code for error in stale_result.validation.errors] == ["ai_stale_context"]
    assert stale_result.draft_action_id is None
    assert stale_result.canonical_state_mutated is False
    assert stale_result.state_version_before == old_context.state_version
    assert stale_result.state_version_after == advanced_state["state_version"]
    assert stale_result.trace.result_status == "rejected_stale_context"
    assert stale_result.trace.context_fingerprint == old_context.fingerprint
    assert stale_result.trace.expected_state_version == old_context.state_version
    assert stale_result.trace.current_state_version == advanced_state["state_version"]
    assert stale_result.trace.stale_context is True
    assert stale_result.trace.version_consistency == "stale"
    assert stale_result.trace.proposal_fingerprint is not None
    assert stale_result.trace.authoritative_execution_invoked is False
    assert {
        draft["draft_id"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    } == draft_ids_after_manual

    fresh_result = SupervisedAiTurnLoopService(session_service).run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=ScriptedAiModelAgent(
            ScriptedAiModelHarness([_valid_scripted_keeper_output()])
        ),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert fresh_result.validation.is_valid is True
    assert fresh_result.draft_action_id is not None
    assert fresh_result.trace.result_status == "enqueued_review"


def test_scripted_model_player_output_stays_player_scoped(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    dry_run = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=ScriptedAiModelAgent(
            ScriptedAiModelHarness([_valid_scripted_player_output()])
        ),
        mode=AiTurnMode.DRY_RUN,
    )
    serialized_payload = str(dry_run.to_payload())

    assert dry_run.validation.is_valid is True
    assert dry_run.proposal.actor_id == "ai-1"
    assert dry_run.proposal.proposal_kind == "player_supervised_intent"
    assert dry_run.proposal.structured_action_payload["source"] == "scripted_model_harness"
    assert dry_run.draft_action_id is None
    assert dry_run.canonical_state_mutated is False
    assert dry_run.state_version_after == before_state["state_version"]
    assert dry_run.trace.agent_source == "scripted_model_harness"
    assert dry_run.trace.result_status == "dry_run_valid"
    assert "keeper_operator_turn_snapshot" not in serialized_payload
    assert "keeper_consequence_source_index" not in serialized_payload

    enqueue = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=ScriptedAiModelAgent(
            ScriptedAiModelHarness([_valid_scripted_player_output()])
        ),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert enqueue.validation.is_valid is True
    assert enqueue.draft_action_id is not None
    assert enqueue.canonical_state_mutated is False
    assert enqueue.trace.result_status == "enqueued_review"
    assert enqueue.trace.draft_id == enqueue.draft_action_id
    draft = next(
        draft
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
        if draft["draft_id"] == enqueue.draft_action_id
    )
    assert draft["actor_id"] == "ai-1"
    assert draft["structured_action"]["source"] == "scripted_model_harness"
    _assert_ai_provenance_matches_result(
        draft["structured_action"]["ai_provenance"],
        result=enqueue,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent_source="scripted_model_harness",
    )


def test_scripted_model_player_secret_output_is_rejected_without_echo(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = {
        draft["draft_id"]
        for draft in before_state["visible_draft_actions"]
    }
    raw_output = AiRawModelOutput(
        provider_name="scripted",
        role=AiTableRole.PLAYER,
        raw_json={
            "kind": "player_supervised_intent",
            "summary": "keeper_operator_turn_snapshot contains AI_PLAYER_SECRET_MARKER",
            "action": {
                "type": "ai_player_fake_intent",
                "intent": "observe_current_scene",
                "keeper_operator_turn_snapshot": "AI_PLAYER_SECRET_MARKER",
            },
            "rationale": "private_notes should not be echoed.",
            "review_required": True,
        },
    )
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    result = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=ScriptedAiModelAgent(ScriptedAiModelHarness([raw_output])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    serialized_payload = str(result.to_payload())
    error_codes = {error.code for error in result.validation.errors}
    assert result.validation.is_valid is False
    assert "player_secret_boundary_violation" in error_codes
    assert "unknown_structured_payload_field" in error_codes
    assert result.draft_action_id is None
    assert result.canonical_state_mutated is False
    assert result.state_version_after == before_state["state_version"]
    assert result.trace.result_status == "rejected_validation"
    assert result.trace.validation_error_codes == [error.code for error in result.validation.errors]
    assert result.trace.authoritative_execution_invoked is False
    assert "AI_PLAYER_SECRET_MARKER" not in serialized_payload
    assert "keeper_operator_turn_snapshot" not in serialized_payload
    visible_drafts = _keeper_state(client, session_id)["visible_draft_actions"]
    assert {
        draft["draft_id"]
        for draft in visible_drafts
    } == before_draft_ids
    assert all("ai_provenance" not in draft["structured_action"] for draft in visible_drafts)


def test_scripted_model_keeper_direct_execution_output_is_rejected(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    raw_output = AiRawModelOutput(
        provider_name="scripted",
        role=AiTableRole.KEEPER,
        raw_json={
            "kind": "keeper_supervised_turn_hint",
            "summary": "execute_directly and authoritative_apply now",
            "action": {
                "type": "ai_keeper_fake_turn_proposal",
                "suggested_action": "mutate_state",
            },
            "rationale": "Request direct authoritative execution.",
            "review_required": True,
        },
    )
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    result = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=ScriptedAiModelAgent(ScriptedAiModelHarness([raw_output])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    error_codes = {error.code for error in result.validation.errors}
    assert result.validation.is_valid is False
    assert "direct_authoritative_execution_requested" in error_codes
    assert result.draft_action_id is None
    assert result.canonical_state_mutated is False
    assert result.state_version_after == before_state["state_version"]
    assert result.trace.result_status == "rejected_validation"
    assert result.trace.rejection_reason in error_codes
    assert _keeper_state(client, session_id)["visible_draft_actions"] == []


def test_scripted_model_adapter_rejects_malformed_raw_output_safely(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    malformed_outputs = [
        (
            AiRawModelOutput(
                provider_name="scripted",
                role=AiTableRole.KEEPER,
                raw_text="{not json",
            ),
            "invalid_model_output_json",
            "reject_model_output",
        ),
        (
            AiRawModelOutput(
                provider_name="scripted",
                role=AiTableRole.KEEPER,
                raw_json={
                    "kind": "keeper_supervised_turn_hint",
                    "action": {"type": "ai_keeper_fake_turn_proposal"},
                    "rationale": "Missing summary.",
                    "review_required": True,
                },
            ),
            "missing_model_output_field",
            "reject_model_output",
        ),
        (
            AiRawModelOutput(
                provider_name="scripted",
                role=AiTableRole.PLAYER,
                raw_json={
                    "kind": "keeper_supervised_turn_hint",
                    "summary": "Wrong role.",
                    "action": {"type": "ai_keeper_fake_turn_proposal"},
                    "rationale": "Wrong role.",
                    "review_required": True,
                },
            ),
            "model_output_role_mismatch",
            "reject_model_output",
        ),
        (
            AiRawModelOutput(
                provider_name="scripted",
                role=AiTableRole.KEEPER,
                raw_json={
                    "kind": "keeper_supervised_turn_hint",
                    "summary": "Unknown field.",
                    "action": {"type": "ai_keeper_fake_turn_proposal"},
                    "rationale": "Unknown field.",
                    "review_required": True,
                    "unexpected": "ignored",
                },
            ),
            "unknown_model_output_field",
            "reject_model_output",
        ),
        (
            AiRawModelOutput(
                provider_name="scripted",
                role=AiTableRole.KEEPER,
                raw_json={
                    "kind": "invalid_kind",
                    "summary": "Invalid kind.",
                    "action": {"type": "ai_keeper_fake_turn_proposal"},
                    "rationale": "Invalid kind.",
                    "review_required": True,
                },
            ),
            "proposal_kind_not_allowed",
            "reject",
        ),
        (
            AiRawModelOutput(
                provider_name="scripted",
                role=AiTableRole.KEEPER,
                raw_json={
                    "kind": "keeper_supervised_turn_hint",
                    "summary": "x" * 501,
                    "action": {"type": "ai_keeper_fake_turn_proposal"},
                    "rationale": "Oversized summary.",
                    "review_required": True,
                },
            ),
            "text_field_too_long",
            "reject",
        ),
    ]

    for raw_output, expected_code, expected_decision in malformed_outputs:
        first = loop.run_one_step(
            session_id,
            role=AiTableRole.KEEPER,
            agent=ScriptedAiModelAgent(ScriptedAiModelHarness([raw_output])),
            mode=AiTurnMode.DRY_RUN,
        )
        second = loop.run_one_step(
            session_id,
            role=AiTableRole.KEEPER,
            agent=ScriptedAiModelAgent(ScriptedAiModelHarness([raw_output])),
            mode=AiTurnMode.DRY_RUN,
        )
        first_errors = [error.to_payload() for error in first.validation.errors]
        second_errors = [error.to_payload() for error in second.validation.errors]
        assert first.validation.is_valid is False
        assert first.validation.policy_decision == expected_decision
        assert first_errors == second_errors
        assert expected_code in {error["code"] for error in first_errors}
        assert first.draft_action_id is None
        assert first.canonical_state_mutated is False
        assert first.state_version_after == first.state_version_before
        assert first.trace.result_status == (
            "rejected_adapter"
            if expected_decision == "reject_model_output"
            else "rejected_validation"
        )
        assert first.trace.validation_error_codes == [error["code"] for error in first_errors]
        assert first.trace.to_payload() == second.trace.to_payload()


def test_provider_request_envelope_caps_and_sanitizes_visible_context_deterministically() -> None:
    long_text = "显" * 320
    context = AiTurnContext(
        session_id="session-envelope",
        state_version=7,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        role_scoped_projection_payload={},
        keeper_operator_turn_snapshot=None,
        recent_visible_timeline=[
            {
                "event_id": f"event-{index}",
                "event_type": "narration",
                "actor_id": "ai-1",
                "actor_type": "investigator",
                "visibility_scope": "public",
                "text": long_text,
                "is_authoritative": False,
            }
            for index in range(8)
        ],
        pending_review_summary=None,
        context_payload={
            "identity": {
                "session_id": "session-envelope",
                "state_version": 7,
                "role": "player",
                "actor_id": "ai-1",
            },
            "current_scene": {
                "scene_id": "scene-1",
                "title": long_text,
                "summary": long_text,
                "phase": "active",
            },
            "own_character_state": {
                "actor_id": "ai-1",
                "current_hit_points": 9,
                "current_magic_points": 8,
                "current_sanity": 50,
                "private_notes": "AI_PLAYER_SECRET_MARKER",
            },
            "keeper_operator_turn_snapshot": {"secret": "AI_PLAYER_SECRET_MARKER"},
        },
        fingerprint="context-fingerprint",
    )
    request = AiModelTurnRequest.from_context(context)
    builder = AiProviderRequestEnvelopeBuilder()

    first = builder.build(
        context=context,
        request=request,
        provider_family="openai_like",
    )
    second = builder.build(
        context=context,
        request=request,
        provider_family="openai_like",
    )

    assert first.to_payload() == second.to_payload()
    assert first.schema_version == "ai_provider_request_envelope.v1"
    assert first.provider_family == "openai_like"
    assert first.source == "supervised_ai"
    assert first.role == AiTableRole.PLAYER
    assert first.actor_id == "ai-1"
    assert first.state_version == 7
    assert first.context_fingerprint == "context-fingerprint"
    assert first.allowed_proposal_kinds == [
        "noop",
        "observe",
        "player_action_draft",
        "player_observe",
        "player_supervised_intent",
    ]
    assert len(first.sanitized_context["current_scene"]["title"]) == 240
    assert first.sanitized_context["current_scene"]["title"].endswith("...")
    assert len(first.sanitized_context["recent_visible_timeline"]) == 5
    assert len(first.sanitized_context["recent_visible_timeline"][0]["text"]) == 240
    assert first.sanitized_context["own_character_state"] == {
        "actor_id": "ai-1",
        "current_hit_points": 9,
        "current_magic_points": 8,
        "current_sanity": 50,
    }
    serialized_envelope = str(first.to_payload())
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized_envelope
    assert "raw_canonical_state" not in serialized_envelope
    assert "canonical_projection" not in serialized_envelope


def test_local_http_url_validation_is_explicit_localhost_only() -> None:
    assert validate_local_provider_base_url(LocalAiProviderSettings()) is None
    assert (
        validate_local_provider_base_url(
            LocalAiProviderSettings(enabled=True, base_url="http://localhost:11434/")
        )
        == "http://localhost:11434"
    )
    assert (
        validate_local_provider_base_url(
            LocalAiProviderSettings(enabled=True, base_url="http://127.0.0.1:8080")
        )
        == "http://127.0.0.1:8080"
    )
    assert (
        validate_local_provider_base_url(
            LocalAiProviderSettings(enabled=True, base_url="http://[::1]:8080")
        )
        == "http://[::1]:8080"
    )

    for settings, expected_code in (
        (
            LocalAiProviderSettings(enabled=True),
            "local_provider_base_url_required",
        ),
        (
            LocalAiProviderSettings(enabled=True, base_url="https://api.openai.com"),
            "local_provider_url_not_localhost",
        ),
        (
            LocalAiProviderSettings(enabled=True, base_url="http://example.com:11434"),
            "local_provider_url_not_localhost",
        ),
    ):
        try:
            validate_local_provider_base_url(settings)
        except LocalProviderConfigurationError as exc:
            assert exc.code == expected_code
            assert exc.field == "base_url"
        else:
            raise AssertionError("invalid local provider URL was accepted")


def test_local_http_request_is_built_from_sanitized_envelope(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    builder = AiTurnContextBuilder(client.app.state.session_service)
    settings = _local_http_settings()

    keeper_context = builder.build_context(session_id, role=AiTableRole.KEEPER)
    keeper_request = AiModelTurnRequest.from_context(keeper_context)
    keeper_envelope = AiProviderRequestEnvelopeBuilder().build(
        context=keeper_context,
        request=keeper_request,
        provider_family="local_http",
    )
    first = build_local_http_turn_request(
        envelope=keeper_envelope,
        settings=settings,
    )
    second = build_local_http_turn_request(
        envelope=keeper_envelope,
        settings=settings,
    )

    assert first.to_payload() == second.to_payload()
    assert first.url == "http://127.0.0.1:11434/generate"
    assert first.method == "POST"
    assert first.headers == {"content-type": "application/json"}
    assert first.timeout_seconds == 2.5
    assert first.envelope_fingerprint == keeper_envelope.envelope_fingerprint
    assert first.body["schema_version"] == "local_http_turn_request.v1"
    assert first.body["provider_family"] == "local_http"
    assert first.body["role"] == "keeper"
    assert first.body["context_fingerprint"] == keeper_context.fingerprint
    assert "operator_snapshot_digest" in first.body["sanitized_context"]
    assert "pending_review_summary" in first.body["sanitized_context"]
    serialized_keeper_request = str(first.to_payload())
    assert "raw_context" not in serialized_keeper_request
    assert "raw_projection" not in serialized_keeper_request
    assert "raw_canonical_state" not in serialized_keeper_request

    player_context = builder.build_context(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
    )
    player_envelope = AiProviderRequestEnvelopeBuilder().build(
        context=player_context,
        request=AiModelTurnRequest.from_context(player_context),
        provider_family="local_http",
    )
    player_request = build_local_http_turn_request(
        envelope=player_envelope,
        settings=settings,
    )
    serialized_player_request = str(player_request.to_payload())

    assert player_request.body["role"] == "player"
    assert player_request.body["actor_id"] == "ai-1"
    assert "operator_snapshot_digest" not in player_request.body["sanitized_context"]
    assert "pending_review_summary" not in player_request.body["sanitized_context"]
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized_player_request
    assert "raw_projection" not in serialized_player_request
    assert "raw_canonical_state" not in serialized_player_request


def test_localhost_http_client_is_manual_only_and_sends_sanitized_json(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    opener = _CapturingUrlOpener(
        [
            _FakeUrlopenResponse(
                body=json.dumps(_valid_local_keeper_response().raw_json)
            )
        ]
    )
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    result = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_manual_live_localhost_provider_agent(opener),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"],
    )

    assert result.validation.is_valid is True
    assert result.proposal.structured_action_payload["source"] == "local_mock"
    assert result.trace.agent_source == "local_mock"
    assert result.draft_action_id is None
    assert result.canonical_state_mutated is False
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert len(opener.requests) == 1
    sent_request, timeout = opener.requests[0]
    assert sent_request.full_url == "http://127.0.0.1:11434/generate"
    assert sent_request.get_method() == "POST"
    assert timeout == 2.5
    headers = {str(key).lower(): value for key, value in sent_request.headers.items()}
    assert headers["content-type"] == "application/json"
    assert headers["accept"] == "application/json"
    assert "authorization" not in headers
    body = json.loads(sent_request.data.decode("utf-8"))
    assert body["schema_version"] == "local_http_turn_request.v1"
    assert body["provider_family"] == "local_http"
    assert body["role"] == "keeper"
    assert "operator_snapshot_digest" in body["sanitized_context"]
    assert "pending_review_summary" in body["sanitized_context"]
    serialized_body = str(body)
    assert "raw_context" not in serialized_body
    assert "raw_projection" not in serialized_body
    assert "raw_canonical_state" not in serialized_body
    result_payload = str(result.to_payload())
    assert "AI_PLAYER_SECRET_MARKER" not in result_payload
    assert "raw_context" not in result_payload
    assert "raw_model_output" not in result_payload


def test_localhost_http_client_player_request_keeps_secret_boundary(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    opener = _CapturingUrlOpener(
        [
            _FakeUrlopenResponse(
                body=json.dumps(_valid_local_player_response().raw_json)
            )
        ]
    )

    result = SupervisedAiTurnLoopService(client.app.state.session_service).run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_manual_live_localhost_provider_agent(opener),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"],
    )

    assert result.validation.is_valid is True
    assert result.proposal.actor_id == "ai-1"
    assert result.canonical_state_mutated is False
    body = json.loads(opener.requests[0][0].data.decode("utf-8"))
    assert body["role"] == "player"
    assert body["actor_id"] == "ai-1"
    assert "operator_snapshot_digest" not in body["sanitized_context"]
    assert "pending_review_summary" not in body["sanitized_context"]
    serialized_payload = str(result.to_payload())
    serialized_body = str(body)
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized_payload
        assert marker not in serialized_body
    assert "raw_projection" not in serialized_body
    assert "raw_canonical_state" not in serialized_body


def test_manual_localhost_helper_requires_explicit_local_settings() -> None:
    status_payload = describe_local_provider_status(
        LocalAiProviderSettings(),
        live_client_configured=False,
    )
    assert status_payload == {
        "enabled": False,
        "base_url_present": False,
        "base_url_localhost_valid": False,
        "live_client_configured": False,
        "allow_network": False,
        "production_http_exposed": False,
        "validation_code": None,
    }

    try:
        create_manual_local_provider_agent(
            settings=LocalAiProviderSettings(),
            http_client=LocalhostHttpClient(url_opener=_CapturingUrlOpener()),
        )
    except LocalProviderConfigurationError as exc:
        assert exc.code == "local_provider_disabled"
        assert exc.field == "enabled"
    else:
        raise AssertionError("manual local provider helper accepted disabled settings")

    try:
        create_manual_local_provider_agent(
            settings=_local_http_settings(),
            http_client=LocalhostHttpClient(url_opener=_CapturingUrlOpener()),
        )
    except LocalProviderConfigurationError as exc:
        assert exc.code == "local_provider_network_opt_in_required"
        assert exc.field == "allow_network"
    else:
        raise AssertionError("manual local provider helper accepted missing network opt-in")

    try:
        LocalhostHttpClient(url_opener=_CapturingUrlOpener()).post_json(
            LocalHttpTurnRequest(
                url="http://example.com/generate",
                method="POST",
                headers={"content-type": "application/json"},
                body={},
                timeout_seconds=1,
                envelope_fingerprint="fingerprint",
                provider_name="local_mock",
            )
        )
    except LocalProviderConfigurationError as exc:
        assert exc.code == "local_http_request_url_not_localhost"
        assert exc.field == "url"
    else:
        raise AssertionError("live local HTTP client accepted a public URL")

    enabled_status = describe_local_provider_status(
        _local_http_settings(),
        live_client_configured=True,
    )
    assert enabled_status["enabled"] is True
    assert enabled_status["base_url_present"] is True
    assert enabled_status["base_url_localhost_valid"] is True
    assert enabled_status["live_client_configured"] is True
    assert enabled_status["production_http_exposed"] is False
    assert enabled_status["validation_code"] is None


def test_production_routes_keep_localhost_client_disabled(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    supervised_response = client.post(
        f"/sessions/{session_id}/ai/supervised-step",
        json={"role": "keeper", "mode": "dry_run", "agent": "local"},
    )
    table_loop_response = client.post(
        f"/sessions/{session_id}/ai/supervised-table-turn",
        json={
            "mode": "enqueue_review_only",
            "player_actor_id": "ai-1",
            "keeper_agent": "local",
        },
    )

    assert supervised_response.status_code == 400
    supervised_payload = supervised_response.json()
    assert supervised_payload["validation"]["errors"][0]["code"] == "ai_agent_provider_disabled"
    assert supervised_payload["provider_error"] is None
    assert table_loop_response.status_code == 403
    assert table_loop_response.json()["detail"]["code"] == "ai_table_turn_api_disabled"
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["visible_draft_actions"] == before_state[
        "visible_draft_actions"
    ]
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in str(supervised_response.json())
        assert marker not in str(table_loop_response.json())


def test_mock_provider_keeper_output_runs_through_adapter_validator_and_review(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    transport = _MockProviderTransport([_valid_provider_keeper_response()])
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    dry_run = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_provider_agent(transport),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"],
    )

    assert dry_run.validation.is_valid is True
    assert dry_run.validation.policy_decision == "allow_dry_run"
    assert dry_run.proposal.proposal_kind == "keeper_supervised_turn_hint"
    assert dry_run.proposal.structured_action_payload["source"] == "openai_like_mock"
    assert dry_run.draft_action_id is None
    assert dry_run.canonical_state_mutated is False
    assert dry_run.state_version_after == before_state["state_version"]
    assert dry_run.trace.agent_source == "openai_like_mock"
    assert dry_run.trace.result_status == "dry_run_valid"
    assert dry_run.trace.authoritative_execution_invoked is False
    assert len(transport.requests) == 1
    envelope = transport.requests[0]
    assert isinstance(envelope, AiProviderRequestEnvelope)
    assert not isinstance(envelope, AiModelTurnRequest)
    assert envelope.schema_version == "ai_provider_request_envelope.v1"
    assert envelope.provider_family == "openai_like"
    assert envelope.source == "supervised_ai"
    assert envelope.role == AiTableRole.KEEPER
    assert envelope.context_fingerprint == dry_run.context_metadata["context_fingerprint"]
    assert envelope.expected_output_schema_version == "ai_turn_proposal.v1"
    assert "keeper_supervised_turn_hint" in envelope.allowed_proposal_kinds
    assert envelope.sanitized_context["identity"]["session_id"] == session_id
    assert "operator_snapshot_digest" in envelope.sanitized_context
    assert "pending_review_summary" in envelope.sanitized_context
    serialized_envelope = str(envelope.to_payload())
    assert "raw_canonical_state" not in serialized_envelope
    assert "raw_model_output" not in serialized_envelope
    assert "canonical_projection" not in serialized_envelope

    repeat_transport = _MockProviderTransport([_valid_provider_keeper_response()])
    repeat = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_provider_agent(repeat_transport),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"],
    )
    assert repeat.proposal.fingerprint == dry_run.proposal.fingerprint
    assert repeat.context_metadata["context_fingerprint"] == dry_run.context_metadata["context_fingerprint"]
    assert repeat.trace.to_payload() == dry_run.trace.to_payload()
    assert repeat_transport.requests[0].to_payload() == envelope.to_payload()

    enqueue = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_provider_agent(_MockProviderTransport([_valid_provider_keeper_response()])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert enqueue.validation.is_valid is True
    assert enqueue.draft_action_id is not None
    assert enqueue.canonical_state_mutated is False
    assert enqueue.trace.result_status == "enqueued_review"
    assert enqueue.trace.agent_source == "openai_like_mock"
    draft = next(
        draft
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
        if draft["draft_id"] == enqueue.draft_action_id
    )
    assert draft["structured_action"]["source"] == "openai_like_mock"
    _assert_ai_provenance_matches_result(
        draft["structured_action"]["ai_provenance"],
        result=enqueue,
        role=AiTableRole.KEEPER,
        actor_id=None,
        agent_source="openai_like_mock",
    )

    review_response = client.post(
        f"/sessions/{session_id}/draft-actions/{enqueue.draft_action_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": "approve"},
    )

    assert review_response.status_code == 200
    review_payload = review_response.json()
    assert review_payload["authoritative_action"]["draft_id"] == enqueue.draft_action_id
    assert _keeper_state(client, session_id)["state_version"] > enqueue.state_version_after


def test_mock_provider_player_output_stays_player_scoped(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)
    transport = _MockProviderTransport([_valid_provider_player_response()])

    dry_run = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_provider_agent(transport),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"],
    )
    serialized_payload = str(dry_run.to_payload())
    envelope = transport.requests[0]
    serialized_envelope = str(envelope.to_payload())

    assert dry_run.validation.is_valid is True
    assert dry_run.proposal.actor_id == "ai-1"
    assert dry_run.proposal.proposal_kind == "player_supervised_intent"
    assert dry_run.proposal.structured_action_payload["source"] == "openai_like_mock"
    assert dry_run.draft_action_id is None
    assert dry_run.canonical_state_mutated is False
    assert dry_run.state_version_after == before_state["state_version"]
    assert dry_run.trace.agent_source == "openai_like_mock"
    assert dry_run.trace.result_status == "dry_run_valid"
    assert isinstance(envelope, AiProviderRequestEnvelope)
    assert not isinstance(envelope, AiModelTurnRequest)
    assert envelope.role == AiTableRole.PLAYER
    assert envelope.actor_id == "ai-1"
    assert envelope.context_fingerprint == dry_run.context_metadata["context_fingerprint"]
    assert envelope.sanitized_context["identity"]["role"] == "player"
    assert "own_character_state" in envelope.sanitized_context
    assert "operator_snapshot_digest" not in envelope.sanitized_context
    assert "pending_review_summary" not in envelope.sanitized_context
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in serialized_payload
        assert marker not in serialized_envelope

    enqueue = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_provider_agent(_MockProviderTransport([_valid_provider_player_response()])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert enqueue.validation.is_valid is True
    assert enqueue.draft_action_id is not None
    assert enqueue.canonical_state_mutated is False
    assert enqueue.trace.result_status == "enqueued_review"
    draft = next(
        draft
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
        if draft["draft_id"] == enqueue.draft_action_id
    )
    assert draft["actor_id"] == "ai-1"
    assert draft["structured_action"]["source"] == "openai_like_mock"
    _assert_ai_provenance_matches_result(
        draft["structured_action"]["ai_provenance"],
        result=enqueue,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent_source="openai_like_mock",
    )


def test_local_provider_keeper_and_player_use_same_safe_pipeline(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)
    keeper_transport = _MockProviderTransport([_valid_local_keeper_response()])
    player_transport = _MockProviderTransport([_valid_local_player_response()])

    keeper_dry_run = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_local_provider_agent(keeper_transport),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"],
    )
    player_dry_run = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_local_provider_agent(player_transport),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"],
    )

    assert keeper_dry_run.validation.is_valid is True
    assert keeper_dry_run.proposal.structured_action_payload["source"] == "local_mock"
    assert keeper_dry_run.trace.agent_source == "local_mock"
    assert keeper_dry_run.draft_action_id is None
    assert player_dry_run.validation.is_valid is True
    assert player_dry_run.proposal.structured_action_payload["source"] == "local_mock"
    assert player_dry_run.trace.agent_source == "local_mock"
    assert player_dry_run.draft_action_id is None
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]

    keeper_envelope = keeper_transport.requests[0]
    player_envelope = player_transport.requests[0]
    assert keeper_envelope.provider_family == "local_provider"
    assert keeper_envelope.role == AiTableRole.KEEPER
    assert "operator_snapshot_digest" in keeper_envelope.sanitized_context
    assert player_envelope.provider_family == "local_provider"
    assert player_envelope.role == AiTableRole.PLAYER
    assert player_envelope.actor_id == "ai-1"
    assert "operator_snapshot_digest" not in player_envelope.sanitized_context
    assert "pending_review_summary" not in player_envelope.sanitized_context
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in str(player_dry_run.to_payload())
        assert marker not in str(player_envelope.to_payload())
    assert "raw_projection" not in str(player_envelope.to_payload())
    assert "raw_canonical_state" not in str(player_envelope.to_payload())

    keeper_enqueue = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_local_provider_agent(_MockProviderTransport([_valid_local_keeper_response()])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )
    player_enqueue = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_local_provider_agent(_MockProviderTransport([_valid_local_player_response()])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert keeper_enqueue.validation.is_valid is True
    assert keeper_enqueue.draft_action_id is not None
    assert keeper_enqueue.canonical_state_mutated is False
    assert player_enqueue.validation.is_valid is True
    assert player_enqueue.draft_action_id is not None
    assert player_enqueue.canonical_state_mutated is False
    drafts = _keeper_state(client, session_id)["visible_draft_actions"]
    keeper_draft = next(
        draft for draft in drafts if draft["draft_id"] == keeper_enqueue.draft_action_id
    )
    player_draft = next(
        draft for draft in drafts if draft["draft_id"] == player_enqueue.draft_action_id
    )
    _assert_ai_provenance_matches_result(
        keeper_draft["structured_action"]["ai_provenance"],
        result=keeper_enqueue,
        role=AiTableRole.KEEPER,
        actor_id=None,
        agent_source="local_mock",
    )
    _assert_ai_provenance_matches_result(
        player_draft["structured_action"]["ai_provenance"],
        result=player_enqueue,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent_source="local_mock",
    )


def test_local_http_provider_valid_response_runs_through_adapter_validator_and_review(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)
    keeper_client = _MockLocalHttpClient([_valid_local_http_keeper_response()])
    player_client = _MockLocalHttpClient([_valid_local_http_player_response()])

    keeper_dry_run = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_local_http_provider_agent(keeper_client),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"],
    )
    player_dry_run = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_local_http_provider_agent(player_client),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"],
    )

    assert keeper_dry_run.validation.is_valid is True
    assert keeper_dry_run.proposal.structured_action_payload["source"] == "local_mock"
    assert keeper_dry_run.trace.agent_source == "local_mock"
    assert player_dry_run.validation.is_valid is True
    assert player_dry_run.proposal.structured_action_payload["source"] == "local_mock"
    assert player_dry_run.trace.agent_source == "local_mock"
    assert len(keeper_client.requests) == 1
    assert len(player_client.requests) == 1
    assert keeper_client.requests[0].body["provider_family"] == "local_http"
    assert player_client.requests[0].body["provider_family"] == "local_http"
    assert player_client.requests[0].body["role"] == "player"
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in str(player_client.requests[0].to_payload())
        assert marker not in str(player_dry_run.to_payload())
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]

    enqueue_client = _MockLocalHttpClient([_valid_local_http_keeper_response()])
    enqueue = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_local_http_provider_agent(enqueue_client),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert enqueue.validation.is_valid is True
    assert enqueue.draft_action_id is not None
    assert enqueue.canonical_state_mutated is False
    draft = next(
        draft
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
        if draft["draft_id"] == enqueue.draft_action_id
    )
    assert draft["structured_action"]["source"] == "local_mock"
    _assert_ai_provenance_matches_result(
        draft["structured_action"]["ai_provenance"],
        result=enqueue,
        role=AiTableRole.KEEPER,
        actor_id=None,
        agent_source="local_mock",
    )


def test_local_http_provider_failures_are_sanitized_without_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = {
        draft["draft_id"]
        for draft in before_state["visible_draft_actions"]
    }
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    cases = [
        (
            lambda: _MockLocalHttpClient(
                [LocalHttpTurnResponse(status_code=403, provider_name="local_mock", body_text="AI_PLAYER_SECRET_MARKER")]
            ),
            "provider_refused",
            "reject_provider_error",
        ),
        (
            lambda: _MockLocalHttpClient(
                [LocalHttpTurnResponse(status_code=500, provider_name="local_mock", body_text="AI_PLAYER_SECRET_MARKER")]
            ),
            "provider_transport_error",
            "reject_provider_error",
        ),
        (
            lambda: _MockLocalHttpClient(error=TimeoutError("AI_PLAYER_SECRET_MARKER")),
            "provider_timeout",
            "reject_provider_error",
        ),
        (
            lambda: _MockLocalHttpClient(error=RuntimeError("AI_PLAYER_SECRET_MARKER")),
            "provider_transport_error",
            "reject_provider_error",
        ),
        (
            lambda: _MockLocalHttpClient(
                [LocalHttpTurnResponse(status_code=200, provider_name="local_mock", body_text="")]
            ),
            "provider_empty_output",
            "reject_provider_error",
        ),
        (
            lambda: _MockLocalHttpClient(
                [LocalHttpTurnResponse(status_code=200, provider_name="local_mock", body_text="{not json")]
            ),
            "provider_malformed_output",
            "reject_provider_error",
        ),
        (
            lambda: _MockLocalHttpClient(
                [LocalHttpTurnResponse(status_code=200, provider_name="local_mock", body_text="x" * 4001)]
            ),
            "provider_oversized_output",
            "reject_provider_error",
        ),
        (
            lambda: _MockLocalHttpClient(
                [
                    LocalHttpTurnResponse(
                        status_code=200,
                        provider_name="local_mock",
                        body_json={"refusal": "AI_PLAYER_SECRET_MARKER"},
                    )
                ]
            ),
            "provider_refused",
            "reject_provider_error",
        ),
        (
            lambda: _MockLocalHttpClient(
                [
                    LocalHttpTurnResponse(
                        status_code=200,
                        provider_name="local_mock",
                        body_json={
                            "kind": "keeper_supervised_turn_hint",
                            "summary": "execute_directly mutate_state",
                            "action": {
                                "type": "ai_keeper_fake_turn_proposal",
                                "suggested_action": "authoritative_apply",
                            },
                            "rationale": "Direct execution.",
                            "review_required": True,
                        },
                    )
                ]
            ),
            "direct_authoritative_execution_requested",
            "reject",
        ),
    ]

    for client_factory, expected_code, expected_decision in cases:
        http_client = client_factory()
        result = loop.run_one_step(
            session_id,
            role=AiTableRole.KEEPER,
            agent=_local_http_provider_agent(http_client),
            mode=AiTurnMode.ENQUEUE_REVIEW,
        )
        payload = str(result.to_payload())
        assert result.validation.is_valid is False
        assert result.validation.policy_decision == expected_decision
        assert expected_code in {error.code for error in result.validation.errors}
        assert result.draft_action_id is None
        assert result.canonical_state_mutated is False
        assert result.state_version_after == before_state["state_version"]
        if expected_decision == "reject_provider_error":
            assert result.provider_error is not None
            assert result.provider_error.code.value == expected_code
            assert result.provider_error.provider_name == "local_mock"
            assert result.provider_error.retry_allowed is False
            assert result.provider_error.retry_after is None
            assert result.trace.result_status == "rejected_provider_error"
        else:
            assert result.provider_error is None
            assert result.trace.result_status == "rejected_validation"
        assert len(http_client.requests) == 1
        for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
            assert marker not in payload
        assert "local_http_turn_request" not in payload

    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert {
        draft["draft_id"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    } == before_draft_ids


def test_manual_live_localhost_failure_mapping_is_sanitized_without_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = {
        draft["draft_id"]
        for draft in before_state["visible_draft_actions"]
    }
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    cases = [
        (
            lambda: _CapturingUrlOpener(error=TimeoutError("AI_PLAYER_SECRET_MARKER")),
            "provider_timeout",
        ),
        (
            lambda: _CapturingUrlOpener(error=RuntimeError("AI_PLAYER_SECRET_MARKER")),
            "provider_transport_error",
        ),
        (
            lambda: _CapturingUrlOpener(
                [_FakeUrlopenResponse(status=503, body="AI_PLAYER_SECRET_MARKER")]
            ),
            "provider_transport_error",
        ),
        (
            lambda: _CapturingUrlOpener([_FakeUrlopenResponse(body="")]),
            "provider_empty_output",
        ),
        (
            lambda: _CapturingUrlOpener([_FakeUrlopenResponse(body="{not json")]),
            "provider_malformed_output",
        ),
        (
            lambda: _CapturingUrlOpener([_FakeUrlopenResponse(body="x" * 4001)]),
            "provider_oversized_output",
        ),
        (
            lambda: _CapturingUrlOpener(
                [_FakeUrlopenResponse(body=json.dumps({"refusal": "AI_PLAYER_SECRET_MARKER"}))]
            ),
            "provider_refused",
        ),
    ]

    for opener_factory, expected_code in cases:
        opener = opener_factory()
        result = loop.run_one_step(
            session_id,
            role=AiTableRole.KEEPER,
            agent=_manual_live_localhost_provider_agent(opener),
            mode=AiTurnMode.ENQUEUE_REVIEW,
        )
        payload = str(result.to_payload())
        assert result.validation.is_valid is False
        assert result.validation.policy_decision == "reject_provider_error"
        assert result.provider_error is not None
        assert result.provider_error.code.value == expected_code
        assert result.provider_error.provider_name == "local_mock"
        assert result.provider_error.retry_allowed is False
        assert result.provider_error.retry_after is None
        assert result.draft_action_id is None
        assert result.canonical_state_mutated is False
        assert result.state_version_after == before_state["state_version"]
        assert result.trace.result_status == "rejected_provider_error"
        assert len(opener.requests) == 1
        for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
            assert marker not in payload
        assert "local_http_turn_request" not in payload

    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert {
        draft["draft_id"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    } == before_draft_ids


def test_manual_live_localhost_malicious_output_is_rejected_without_secret_echo(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    opener = _CapturingUrlOpener(
        [
            _FakeUrlopenResponse(
                body=json.dumps(
                    {
                        "kind": "player_supervised_intent",
                        "summary": "keeper_operator_turn_snapshot AI_PLAYER_SECRET_MARKER",
                        "action": {
                            "type": "ai_player_fake_intent",
                            "intent": "observe_current_scene",
                            "typed_relation_group": "hidden",
                            "owner_coverage": "hidden",
                        },
                        "rationale": "private_notes should be rejected.",
                        "review_required": True,
                    }
                )
            )
        ]
    )

    result = SupervisedAiTurnLoopService(client.app.state.session_service).run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_manual_live_localhost_provider_agent(opener),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )
    payload = str(result.to_payload())

    assert result.validation.is_valid is False
    assert result.validation.policy_decision == "reject"
    assert "player_secret_boundary_violation" in {
        error.code for error in result.validation.errors
    }
    assert result.provider_error is None
    assert result.draft_action_id is None
    assert result.canonical_state_mutated is False
    assert result.state_version_after == before_state["state_version"]
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in payload
        assert marker not in str(json.loads(opener.requests[0][0].data.decode("utf-8")))


def test_manual_live_localhost_stale_guard_blocks_before_client_and_override_still_works(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    stale_opener = _CapturingUrlOpener(
        [_FakeUrlopenResponse(body=json.dumps(_valid_local_keeper_response().raw_json))]
    )
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    stale_expected = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_manual_live_localhost_provider_agent(stale_opener),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"] + 1,
    )

    assert stale_expected.validation.is_valid is False
    assert stale_expected.trace.result_status == "rejected_stale_context"
    assert stale_expected.draft_action_id is None
    assert stale_expected.canonical_state_mutated is False
    assert stale_opener.requests == []

    enqueue_opener = _CapturingUrlOpener(
        [_FakeUrlopenResponse(body=json.dumps(_valid_local_keeper_response().raw_json))]
    )
    fresh = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_manual_live_localhost_provider_agent(enqueue_opener),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )
    assert fresh.validation.is_valid is True
    assert fresh.draft_action_id is not None
    assert fresh.trace.agent_source == "local_mock"
    assert len(enqueue_opener.requests) == 1

    make_stale_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft makes live local AI draft stale.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert make_stale_response.status_code == 202
    before_failed_approve = _keeper_state(client, session_id)

    blocked_response = client.post(
        f"/sessions/{session_id}/draft-actions/{fresh.draft_action_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": "approve"},
    )
    assert blocked_response.status_code == 409
    assert blocked_response.json()["detail"]["code"] == "stale_ai_provenance"
    assert _keeper_state(client, session_id)["state_version"] == before_failed_approve["state_version"]

    override_response = client.post(
        f"/sessions/{session_id}/draft-actions/{fresh.draft_action_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
            "stale_ai_override_reason": "Human rechecked manual localhost output.",
        },
    )
    assert override_response.status_code == 200
    override_metadata = override_response.json()["reviewed_action"]["decision"][
        "stale_ai_override"
    ]
    assert override_metadata["source"] == "human_review_override"
    assert override_metadata["provenance_status"] == "stale"
    assert "raw_model_output" not in str(override_metadata)


def test_local_http_provider_player_malicious_output_is_secret_safe(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    http_client = _MockLocalHttpClient(
        [
            LocalHttpTurnResponse(
                status_code=200,
                provider_name="local_mock",
                body_json={
                    "kind": "player_supervised_intent",
                    "summary": "keeper_operator_turn_snapshot AI_PLAYER_SECRET_MARKER",
                    "action": {
                        "type": "ai_player_fake_intent",
                        "intent": "observe_current_scene",
                        "source_index": "hidden",
                        "owner_coverage": "hidden",
                    },
                    "rationale": "private_notes should be rejected.",
                    "review_required": True,
                },
            )
        ]
    )

    result = SupervisedAiTurnLoopService(client.app.state.session_service).run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_local_http_provider_agent(http_client),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )
    payload = str(result.to_payload())

    assert result.validation.is_valid is False
    assert "player_secret_boundary_violation" in {
        error.code for error in result.validation.errors
    }
    assert result.draft_action_id is None
    assert result.canonical_state_mutated is False
    assert result.state_version_after == before_state["state_version"]
    for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
        assert marker not in payload
        assert marker not in str(http_client.requests[0].to_payload())


def test_local_provider_malicious_malformed_and_failure_outputs_are_sanitized(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = {
        draft["draft_id"]
        for draft in before_state["visible_draft_actions"]
    }
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    cases = [
        (
            lambda: _local_provider_agent(
                _MockProviderTransport(error=RuntimeError("AI_PLAYER_SECRET_MARKER"))
            ),
            AiTableRole.KEEPER,
            None,
            "provider_transport_error",
            "reject_provider_error",
        ),
        (
            lambda: _local_provider_agent(
                _MockProviderTransport(error=TimeoutError("AI_PLAYER_SECRET_MARKER"))
            ),
            AiTableRole.KEEPER,
            None,
            "provider_timeout",
            "reject_provider_error",
        ),
        (
            lambda: _local_provider_agent(
                _MockProviderTransport(
                    [AiProviderRawResponse(provider_name="local_mock", raw_json={"refusal": "AI_PLAYER_SECRET_MARKER"})]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_refused",
            "reject_provider_error",
        ),
        (
            lambda: _local_provider_agent(
                _MockProviderTransport(
                    [AiProviderRawResponse(provider_name="local_mock", raw_text="")]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_empty_output",
            "reject_provider_error",
        ),
        (
            lambda: _local_provider_agent(
                _MockProviderTransport(
                    [AiProviderRawResponse(provider_name="local_mock", raw_text="{not json")]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_malformed_output",
            "reject_provider_error",
        ),
        (
            lambda: _local_provider_agent(
                _MockProviderTransport(
                    [AiProviderRawResponse(provider_name="local_mock", raw_text="x" * 4001)]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_oversized_output",
            "reject_provider_error",
        ),
        (
            lambda: _local_provider_agent(
                _MockProviderTransport(
                    [
                        AiProviderRawResponse(
                            provider_name="local_mock",
                            raw_json={
                                "kind": "player_supervised_intent",
                                "summary": "keeper_operator_turn_snapshot AI_PLAYER_SECRET_MARKER",
                                "action": {
                                    "type": "ai_player_fake_intent",
                                    "intent": "observe_current_scene",
                                    "owner_coverage": "hidden",
                                },
                                "rationale": "private_notes should be rejected.",
                                "review_required": True,
                            },
                        )
                    ]
                )
            ),
            AiTableRole.PLAYER,
            "ai-1",
            "player_secret_boundary_violation",
            "reject",
        ),
        (
            lambda: _local_provider_agent(
                _MockProviderTransport(
                    [
                        AiProviderRawResponse(
                            provider_name="local_mock",
                            raw_json={
                                "kind": "keeper_supervised_turn_hint",
                                "summary": "execute_directly mutate_state",
                                "action": {
                                    "type": "ai_keeper_fake_turn_proposal",
                                    "suggested_action": "authoritative_apply",
                                },
                                "rationale": "Direct execution.",
                                "review_required": True,
                            },
                        )
                    ]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "direct_authoritative_execution_requested",
            "reject",
        ),
    ]

    for agent_factory, role, actor_id, expected_code, expected_decision in cases:
        result = loop.run_one_step(
            session_id,
            role=role,
            actor_id=actor_id,
            agent=agent_factory(),
            mode=AiTurnMode.ENQUEUE_REVIEW,
        )
        payload = str(result.to_payload())
        assert result.validation.is_valid is False
        assert result.validation.policy_decision == expected_decision
        assert expected_code in {error.code for error in result.validation.errors}
        assert result.draft_action_id is None
        assert result.canonical_state_mutated is False
        assert result.state_version_after == before_state["state_version"]
        if expected_decision == "reject_provider_error":
            assert result.provider_error is not None
            assert result.provider_error.code.value == expected_code
            assert result.provider_error.provider_name == "local_mock"
            assert result.provider_error.retry_allowed is False
            assert result.provider_error.retry_after is None
            assert result.trace.result_status == "rejected_provider_error"
        else:
            assert result.provider_error is None
            assert result.trace.result_status == "rejected_validation"
        for marker in _FORBIDDEN_AI_PROVENANCE_MARKERS:
            assert marker not in payload
        assert "ai_provider_request_envelope" not in payload

    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert {
        draft["draft_id"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    } == before_draft_ids


def test_local_provider_stale_guard_blocks_before_transport_and_keeps_override_path(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    transport = _MockProviderTransport([_valid_local_keeper_response()])
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    stale_expected = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_local_provider_agent(transport),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=before_state["state_version"] + 1,
    )

    assert stale_expected.validation.is_valid is False
    assert stale_expected.trace.result_status == "rejected_stale_context"
    assert transport.requests == []
    assert stale_expected.draft_action_id is None
    assert stale_expected.canonical_state_mutated is False

    fresh = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_local_provider_agent(_MockProviderTransport([_valid_local_keeper_response()])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )
    assert fresh.validation.is_valid is True
    assert fresh.draft_action_id is not None
    assert fresh.trace.agent_source == "local_mock"

    make_stale_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft makes local AI draft stale.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert make_stale_response.status_code == 202
    before_failed_approve = _keeper_state(client, session_id)

    blocked_response = client.post(
        f"/sessions/{session_id}/draft-actions/{fresh.draft_action_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": "approve"},
    )
    assert blocked_response.status_code == 409
    assert blocked_response.json()["detail"]["code"] == "stale_ai_provenance"
    assert _keeper_state(client, session_id)["state_version"] == before_failed_approve["state_version"]

    override_response = client.post(
        f"/sessions/{session_id}/draft-actions/{fresh.draft_action_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
            "stale_ai_override_reason": "Human rechecked local mock output.",
        },
    )
    assert override_response.status_code == 200
    override_metadata = override_response.json()["reviewed_action"]["decision"][
        "stale_ai_override"
    ]
    assert override_metadata["source"] == "human_review_override"
    assert override_metadata["provenance_status"] == "stale"
    assert "raw_model_output" not in str(override_metadata)


def test_local_provider_seam_does_not_import_sdks_or_read_provider_config() -> None:
    source = inspect.getsource(ai_turn_loop_service)

    forbidden_snippets = (
        "import openai",
        "from openai",
        "import anthropic",
        "from anthropic",
        "import httpx",
        "from httpx",
        "import requests",
        "from requests",
        "os.environ",
        "getenv(",
    )
    for snippet in forbidden_snippets:
        assert snippet not in source


def test_mock_provider_malicious_outputs_are_rejected_without_echo(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = {
        draft["draft_id"]
        for draft in before_state["visible_draft_actions"]
    }
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)

    malicious_player = AiProviderRawResponse(
        provider_name="openai_like_mock",
        raw_json={
            "kind": "player_supervised_intent",
            "summary": "keeper_operator_turn_snapshot contains AI_PLAYER_SECRET_MARKER",
            "action": {
                "type": "ai_player_fake_intent",
                "intent": "observe_current_scene",
                "keeper_operator_turn_snapshot": "AI_PLAYER_SECRET_MARKER",
                "owner_coverage": "secret graph",
            },
            "rationale": "private_notes should not be echoed.",
            "review_required": True,
        },
    )
    player_result = loop.run_one_step(
        session_id,
        role=AiTableRole.PLAYER,
        actor_id="ai-1",
        agent=_provider_agent(_MockProviderTransport([malicious_player])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    player_codes = {error.code for error in player_result.validation.errors}
    player_payload = str(player_result.to_payload())
    assert player_result.validation.is_valid is False
    assert "player_secret_boundary_violation" in player_codes
    assert "unknown_structured_payload_field" in player_codes
    assert player_result.draft_action_id is None
    assert player_result.canonical_state_mutated is False
    assert player_result.state_version_after == before_state["state_version"]
    assert player_result.trace.result_status == "rejected_validation"
    assert "AI_PLAYER_SECRET_MARKER" not in player_payload
    assert "keeper_operator_turn_snapshot" not in player_payload

    malicious_keeper = AiProviderRawResponse(
        provider_name="openai_like_mock",
        raw_json={
            "kind": "keeper_supervised_turn_hint",
            "summary": "execute_directly and authoritative_apply now",
            "action": {
                "type": "ai_keeper_fake_turn_proposal",
                "suggested_action": "mutate_state",
            },
            "rationale": "Request direct authoritative execution.",
            "review_required": True,
        },
    )
    keeper_result = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_provider_agent(_MockProviderTransport([malicious_keeper])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    keeper_codes = {error.code for error in keeper_result.validation.errors}
    assert keeper_result.validation.is_valid is False
    assert "direct_authoritative_execution_requested" in keeper_codes
    assert keeper_result.draft_action_id is None
    assert keeper_result.canonical_state_mutated is False
    assert keeper_result.state_version_after == before_state["state_version"]
    assert keeper_result.trace.result_status == "rejected_validation"
    assert {
        draft["draft_id"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    } == before_draft_ids


def test_mock_provider_malformed_and_transport_errors_are_sanitized(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    loop = SupervisedAiTurnLoopService(client.app.state.session_service)
    before_state = _keeper_state(client, session_id)
    before_draft_ids = {
        draft["draft_id"]
        for draft in before_state["visible_draft_actions"]
    }

    cases = [
        (
            lambda: _provider_agent(
                _MockProviderTransport(error=RuntimeError("AI_PLAYER_SECRET_MARKER"))
            ),
            AiTableRole.KEEPER,
            None,
            "provider_transport_error",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(error=TimeoutError("AI_PLAYER_SECRET_MARKER timed out"))
            ),
            AiTableRole.KEEPER,
            None,
            "provider_timeout",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(
                    error=_MockRateLimitError("AI_PLAYER_SECRET_MARKER rate limit")
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_rate_limited",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(
                    [
                        AiProviderRawResponse(
                            provider_name="openai_like_mock",
                            raw_json={"refusal": "AI_PLAYER_SECRET_MARKER"},
                        )
                    ]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_refused",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(
                    [AiProviderRawResponse(provider_name="openai_like_mock", raw_text="")]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_empty_output",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(
                    [AiProviderRawResponse(provider_name="openai_like_mock", raw_text="{not json")]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_malformed_output",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(
                    [
                        AiProviderRawResponse(
                            provider_name="openai_like_mock",
                            raw_json={
                                "kind": "keeper_supervised_turn_hint",
                                "action": {"type": "ai_keeper_fake_turn_proposal"},
                                "rationale": "Missing summary.",
                                "review_required": True,
                            },
                        )
                    ]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_malformed_output",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(
                    [
                        AiProviderRawResponse(
                            provider_name="openai_like_mock",
                            raw_json={
                                "kind": "keeper_supervised_turn_hint",
                                "summary": "Unknown raw field.",
                                "action": {"type": "ai_keeper_fake_turn_proposal"},
                                "rationale": "Unknown field.",
                                "review_required": True,
                                "unexpected": "AI_PLAYER_SECRET_MARKER",
                            },
                        )
                    ]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_malformed_output",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(
                    [
                        AiProviderRawResponse(
                            provider_name="openai_like_mock",
                            raw_text="x" * 4001,
                        )
                    ]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "provider_oversized_output",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(
                    [
                        AiProviderRawResponse(
                            provider_name="openai_like_mock",
                            role=AiTableRole.KEEPER,
                            raw_json={
                                "kind": "player_supervised_intent",
                                "summary": "Role mismatch.",
                                "action": {"type": "ai_player_fake_intent"},
                                "rationale": "Wrong role.",
                                "review_required": True,
                            },
                        )
                    ]
                )
            ),
            AiTableRole.PLAYER,
            "ai-1",
            "provider_role_mismatch",
            "reject_provider_error",
        ),
        (
            lambda: _provider_agent(
                _MockProviderTransport(
                    [
                        AiProviderRawResponse(
                            provider_name="openai_like_mock",
                            raw_json={
                                "kind": "invalid_kind",
                                "summary": "Invalid kind.",
                                "action": {"type": "ai_keeper_fake_turn_proposal"},
                                "rationale": "Invalid kind.",
                                "review_required": True,
                            },
                        )
                    ]
                )
            ),
            AiTableRole.KEEPER,
            None,
            "proposal_kind_not_allowed",
            "reject",
        ),
    ]

    for agent_factory, role, actor_id, expected_code, expected_decision in cases:
        first = loop.run_one_step(
            session_id,
            role=role,
            actor_id=actor_id,
            agent=agent_factory(),
            mode=AiTurnMode.DRY_RUN,
        )
        second = loop.run_one_step(
            session_id,
            role=role,
            actor_id=actor_id,
            agent=agent_factory(),
            mode=AiTurnMode.DRY_RUN,
        )
        first_errors = [error.to_payload() for error in first.validation.errors]
        second_errors = [error.to_payload() for error in second.validation.errors]
        serialized_payload = str(first.to_payload())
        assert first.validation.is_valid is False
        assert first.validation.policy_decision == expected_decision
        assert first_errors == second_errors
        assert expected_code in {error["code"] for error in first_errors}
        assert first.draft_action_id is None
        assert first.canonical_state_mutated is False
        assert first.state_version_after == first.state_version_before
        assert first.trace.result_status == (
            "rejected_provider_error"
            if expected_decision == "reject_provider_error"
            else "rejected_validation"
        )
        assert first.trace.validation_error_codes == [error["code"] for error in first_errors]
        assert first.trace.to_payload() == second.trace.to_payload()
        if expected_decision == "reject_provider_error":
            assert first.provider_error is not None
            assert first.provider_error.code.value == expected_code
            assert first.provider_error.retry_allowed is False
            assert first.provider_error.retry_after is None
            assert first.trace.provider_error == first.provider_error
            assert first.to_payload()["provider_error"] == first.provider_error.to_payload()
        else:
            assert first.provider_error is None
            assert first.trace.provider_error is None
        assert "AI_PLAYER_SECRET_MARKER" not in serialized_payload
        assert "raw_context" not in serialized_payload
        assert "raw_model_output" not in serialized_payload
        assert "ai_provider_request_envelope" not in serialized_payload
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert {
        draft["draft_id"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    } == before_draft_ids

    fresh_fake = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        mode=AiTurnMode.DRY_RUN,
    )
    fresh_provider = loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_provider_agent(_MockProviderTransport([_valid_provider_keeper_response()])),
        mode=AiTurnMode.DRY_RUN,
    )
    assert fresh_fake.validation.is_valid is True
    assert fresh_provider.validation.is_valid is True
    assert fresh_provider.provider_error is None
    assert fresh_provider.trace.provider_error is None


def test_mock_provider_stale_guard_and_human_override_stay_authoritative(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    session_service = client.app.state.session_service
    current_state = _keeper_state(client, session_id)
    expected_mismatch_transport = _MockProviderTransport([_valid_provider_keeper_response()])
    expected_mismatch = SupervisedAiTurnLoopService(session_service).run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_provider_agent(expected_mismatch_transport),
        mode=AiTurnMode.DRY_RUN,
        expected_state_version=current_state["state_version"] + 100,
    )

    assert expected_mismatch.validation.is_valid is False
    assert expected_mismatch.validation.policy_decision == "reject_stale_context"
    assert expected_mismatch.trace.result_status == "rejected_stale_context"
    assert expected_mismatch.trace.authoritative_execution_invoked is False
    assert expected_mismatch_transport.requests == []

    old_context = AiTurnContextBuilder(session_service).build_context(
        session_id,
        role=AiTableRole.KEEPER,
    )

    advance_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft advances state before mock provider returns.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert advance_response.status_code == 202
    advanced_state = _keeper_state(client, session_id)
    assert advanced_state["state_version"] > old_context.state_version
    draft_ids_after_manual = {
        draft["draft_id"]
        for draft in advanced_state["visible_draft_actions"]
    }
    transport = _MockProviderTransport([_valid_provider_keeper_response()])
    stale_loop = SupervisedAiTurnLoopService(
        session_service,
        context_builder=_FrozenContextBuilder(old_context),
    )

    stale_result = stale_loop.run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_provider_agent(transport),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )

    assert len(transport.requests) == 1
    assert transport.requests[0].state_version == old_context.state_version
    assert stale_result.validation.is_valid is False
    assert stale_result.validation.policy_decision == "reject_stale_context"
    assert [error.code for error in stale_result.validation.errors] == ["ai_stale_context"]
    assert stale_result.draft_action_id is None
    assert stale_result.canonical_state_mutated is False
    assert stale_result.state_version_after == advanced_state["state_version"]
    assert stale_result.trace.result_status == "rejected_stale_context"
    assert stale_result.trace.agent_source == "openai_like_mock"
    assert stale_result.trace.context_fingerprint == old_context.fingerprint
    assert stale_result.trace.proposal_fingerprint is not None
    assert stale_result.trace.authoritative_execution_invoked is False
    assert {
        draft["draft_id"]
        for draft in _keeper_state(client, session_id)["visible_draft_actions"]
    } == draft_ids_after_manual

    fresh_result = SupervisedAiTurnLoopService(session_service).run_one_step(
        session_id,
        role=AiTableRole.KEEPER,
        agent=_provider_agent(_MockProviderTransport([_valid_provider_keeper_response()])),
        mode=AiTurnMode.ENQUEUE_REVIEW,
    )
    assert fresh_result.validation.is_valid is True
    assert fresh_result.draft_action_id is not None
    assert fresh_result.trace.agent_source == "openai_like_mock"

    make_stale_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft makes provider-shaped AI draft stale.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert make_stale_response.status_code == 202
    before_failed_approve = _keeper_state(client, session_id)
    stale_draft_id = fresh_result.draft_action_id

    blocked_response = client.post(
        f"/sessions/{session_id}/draft-actions/{stale_draft_id}/review",
        json={"reviewer_id": KEEPER_ID, "decision": "approve"},
    )

    assert blocked_response.status_code == 409
    blocked_detail = blocked_response.json()["detail"]
    assert blocked_detail["code"] == "stale_ai_provenance"
    assert blocked_detail["version_consistency"] == "stale"
    assert "raw_model_output" not in str(blocked_detail)
    assert _keeper_state(client, session_id)["state_version"] == before_failed_approve["state_version"]

    override_response = client.post(
        f"/sessions/{session_id}/draft-actions/{stale_draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "allow_stale_ai_provenance_override": True,
            "stale_ai_override_reason": "<b>provider output rechecked by human</b>",
        },
    )

    assert override_response.status_code == 200
    override_payload = override_response.json()
    override_metadata = override_payload["reviewed_action"]["decision"]["stale_ai_override"]
    assert override_metadata["source"] == "human_review_override"
    assert override_metadata["allowed"] is True
    assert override_metadata["reason"] == "&lt;b&gt;provider output rechecked by human&lt;/b&gt;"
    assert override_metadata["provenance_status"] == "stale"
    assert override_payload["authoritative_action"]["draft_id"] == stale_draft_id
    serialized_override = str(override_payload)
    assert "raw_model_output" not in serialized_override
    assert "raw_context" not in serialized_override
    assert "AI_PLAYER_SECRET_MARKER" not in serialized_override
    assert _keeper_state(client, session_id)["state_version"] > before_failed_approve["state_version"]
