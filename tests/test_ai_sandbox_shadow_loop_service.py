from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from coc_runner.application import ai_sandbox_shadow_loop_service
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_loop_contract import (
    AiSandboxShadowCollectedProposal,
    AiSandboxShadowContextReference,
    AiSandboxShadowDryRunPortResult,
    AiSandboxShadowLoopDbProbeSnapshot,
    AiSandboxShadowLoopPortSet,
    AiSandboxShadowLoopRequest,
    AiSandboxShadowLoopStopReason,
    AiSandboxShadowMemoryDigest,
    AiSandboxShadowSafetyScanResult,
    AiSandboxShadowVisibleSummaryReference,
)
from coc_runner.application.ai_sandbox_shadow_loop_service import (
    AiSandboxShadowLoopService,
)
from coc_runner.application.ai_sandbox_shadow_preview_contract import (
    AiSandboxShadowMemoryEntry,
)


def _request(**overrides: object) -> AiSandboxShadowLoopRequest:
    payload = {
        "session_id": "session-shadow-loop",
        "scenario_title": "雾港旅店的低语",
        "scene_label": "旅店账房",
        "base_state_version": 2,
        "keeper_actor_id": "keeper",
        "player_actor_ids": ("ai-investigator-1", "ai-investigator-2"),
        "max_rounds": 2,
        "base_url": "http://127.0.0.1:11500",
        "timeout_seconds": 15,
        "output_dir": "build-artifacts/local-model-baseline/phase15o",
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "dry_run_only": True,
        "no_auto_approve": True,
    }
    payload.update(overrides)
    return AiSandboxShadowLoopRequest.build(**payload)


class _FakeContextLoader:
    def __init__(
        self,
        *,
        missing_actor: str | None = None,
        state_mismatch_actor: str | None = None,
    ) -> None:
        self.calls: list[tuple[str, str, int]] = []
        self.missing_actor = missing_actor
        self.state_mismatch_actor = state_mismatch_actor

    def load_context(
        self,
        *,
        session_id: str,
        actor_id: str,
        base_state_version: int,
    ) -> AiSandboxShadowContextReference:
        self.calls.append((session_id, actor_id, base_state_version))
        if actor_id == self.missing_actor:
            return AiSandboxShadowContextReference(
                session_id=session_id,
                actor_id=actor_id,
                base_state_version=base_state_version,
                context_fingerprint="context-fp",
                metadata={"stop_reason": "actor_missing"},
            )
        state_version = (
            base_state_version + 1
            if actor_id == self.state_mismatch_actor
            else base_state_version
        )
        return AiSandboxShadowContextReference(
            session_id=session_id,
            actor_id=actor_id,
            base_state_version=state_version,
            context_fingerprint=f"context-{actor_id}-{base_state_version}",
        )


class _FakeVisibleSummaryBuilder:
    def __init__(self, *, stale_actor: str | None = None) -> None:
        self.calls: list[tuple[str, int]] = []
        self.stale_actor = stale_actor

    def build_visible_summary(
        self,
        *,
        actor_id: str,
        round_index: int,
        context: AiSandboxShadowContextReference,
        synthetic_memory_digest: AiSandboxShadowMemoryDigest,
    ) -> AiSandboxShadowVisibleSummaryReference:
        self.calls.append((actor_id, round_index))
        return AiSandboxShadowVisibleSummaryReference(
            actor_id=actor_id,
            round_index=round_index,
            state_version=(
                context.base_state_version + 1
                if actor_id == self.stale_actor
                else context.base_state_version
            ),
            context_fingerprint=context.context_fingerprint,
            summary_fingerprint=(
                f"summary-{actor_id}-{round_index}-"
                f"{synthetic_memory_digest.digest_fingerprint}"
            ),
        )


class _FakeDryRunClient:
    def __init__(
        self,
        *,
        provider_error_actor: str | None = None,
        timeout_actor: str | None = None,
        include_raw_marker: bool = False,
    ) -> None:
        self.calls: list[tuple[str, int]] = []
        self.provider_error_actor = provider_error_actor
        self.timeout_actor = timeout_actor
        self.include_raw_marker = include_raw_marker

    def run_dry_run(
        self,
        *,
        actor_id: str,
        visible_summary: AiSandboxShadowVisibleSummaryReference,
        base_url: str,
        timeout_seconds: int,
    ) -> AiSandboxShadowDryRunPortResult:
        self.calls.append((actor_id, visible_summary.round_index))
        if actor_id == self.provider_error_actor:
            return AiSandboxShadowDryRunPortResult(
                sanitized_result={"actor_id": actor_id},
                provider_error="provider_error",
            )
        if actor_id == self.timeout_actor:
            return AiSandboxShadowDryRunPortResult(
                sanitized_result={"actor_id": actor_id},
                provider_error="timeout",
            )
        result = {
            "actor_id": actor_id,
            "round_index": visible_summary.round_index,
            "visible_summary_fingerprint": visible_summary.summary_fingerprint,
            "proposal": {"summary": "sanitized proposal", "action_label": "observe"},
        }
        if self.include_raw_marker:
            result["debug"] = "raw_model_output should not enter trace"
        return AiSandboxShadowDryRunPortResult(
            sanitized_result=result,
            elapsed_ms=11,
        )


class _FakeCollector:
    def __init__(
        self,
        *,
        validation_rejected_actor: str | None = None,
        repeated_actions: bool = False,
        combat_actor: str | None = None,
    ) -> None:
        self.calls: list[tuple[str, int]] = []
        self.validation_rejected_actor = validation_rejected_actor
        self.repeated_actions = repeated_actions
        self.combat_actor = combat_actor

    def collect(
        self,
        *,
        actor_id: str,
        round_index: int,
        dry_run_result,
    ) -> AiSandboxShadowCollectedProposal:
        self.calls.append((actor_id, round_index))
        action_label = (
            "repeat low information"
            if self.repeated_actions
            else f"observe-{actor_id}-{round_index}"
        )
        summary = f"{actor_id} round {round_index} sanitized summary"
        if actor_id == self.combat_actor:
            action_label = "combat"
            summary = "combat requires deterministic rules"
        return AiSandboxShadowCollectedProposal(
            actor_id=actor_id,
            round_index=round_index,
            summary=summary,
            action_label=action_label,
            rationale="fake sanitized rationale",
            proposal_fingerprint=f"proposal-{actor_id}-{round_index}",
            validation_status=(
                "validation_rejected"
                if actor_id == self.validation_rejected_actor
                else "valid"
            ),
            metadata={"visible_summary": str(dry_run_result.get("visible_summary_fingerprint"))},
        )


class _FakeMemoryStore:
    def __init__(self, *, budget_exhausted_actor: str | None = None) -> None:
        self.append_calls: list[AiSandboxShadowMemoryEntry] = []
        self.digest_calls: list[tuple[str, int]] = []
        self.budget_exhausted_actor = budget_exhausted_actor

    def digest_for_actor(self, *, actor_id: str, round_index: int) -> AiSandboxShadowMemoryDigest:
        self.digest_calls.append((actor_id, round_index))
        return AiSandboxShadowMemoryDigest(
            entry_count=len(self.append_calls),
            character_count=sum(len(entry.summary) for entry in self.append_calls),
            digest_fingerprint=f"digest-{actor_id}-{round_index}",
            budget_remaining=24,
        )

    def append(self, entry: AiSandboxShadowMemoryEntry) -> AiSandboxShadowMemoryDigest:
        self.append_calls.append(entry)
        budget = -1 if entry.actor_id == self.budget_exhausted_actor else 24
        return AiSandboxShadowMemoryDigest(
            entry_count=len(self.append_calls),
            character_count=sum(len(item.summary) for item in self.append_calls),
            digest_fingerprint=f"memory-{len(self.append_calls)}",
            budget_remaining=budget,
        )


class _FakeReadModelBuilder:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def build_read_model(self, *, plan, memory_entries):
        self.calls.append((len(plan.expected_round_indexes), len(memory_entries)))
        return {
            "mode": "fake_shadow_loop_read_model",
            "rounds": list(plan.expected_round_indexes),
            "memory_entry_count": len(memory_entries),
        }


class _FakeArtifactWriter:
    def __init__(self) -> None:
        self.calls: list[tuple[object, object, object]] = []

    def write_artifacts(self, *, plan, run_result, read_model):
        self.calls.append((plan, run_result, read_model))
        return replace(plan.artifact_manifest, write_status="written")


class _FakeSafetyScanner:
    def __init__(self, *, unsafe_actor: str | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.unsafe_actor = unsafe_actor

    def scan_text(self, *, text: str, field: str) -> AiSandboxShadowSafetyScanResult:
        self.calls.append((field, text))
        if self.unsafe_actor and self.unsafe_actor in field:
            return AiSandboxShadowSafetyScanResult(
                is_safe=False,
                violations=(),
                warnings=("unsafe",),
            )
        return AiSandboxShadowSafetyScanResult(is_safe=True, violations=())


class _FakeDbProbe:
    def __init__(self, *, mutate_post: bool = False) -> None:
        self.calls: list[str] = []
        self.mutate_post = mutate_post

    def snapshot(self, *, session_id: str) -> AiSandboxShadowLoopDbProbeSnapshot:
        self.calls.append(session_id)
        draft_count = 1 if self.mutate_post and len(self.calls) > 1 else 0
        return AiSandboxShadowLoopDbProbeSnapshot(
            state_version=2,
            draft_count=draft_count,
            reviewed_count=0,
            authoritative_count=4,
            fingerprint=f"{session_id}-{draft_count}",
        )


class _Harness:
    def __init__(self, **overrides: object) -> None:
        self.context_loader = overrides.get("context_loader") or _FakeContextLoader()
        self.visible_summary = overrides.get("visible_summary") or _FakeVisibleSummaryBuilder()
        self.dry_run = overrides.get("dry_run") or _FakeDryRunClient()
        self.collector = overrides.get("collector") or _FakeCollector()
        self.memory_store = overrides.get("memory_store") or _FakeMemoryStore()
        self.read_model = overrides.get("read_model") or _FakeReadModelBuilder()
        self.artifact_writer = overrides.get("artifact_writer") or _FakeArtifactWriter()
        self.safety_scanner = overrides.get("safety_scanner") or _FakeSafetyScanner()
        self.db_probe = overrides.get("db_probe") or _FakeDbProbe()
        self.ports = AiSandboxShadowLoopPortSet(
            context_loader=self.context_loader,
            visible_summary_builder=self.visible_summary,
            dry_run_client=self.dry_run,
            dry_run_collector=self.collector,
            synthetic_memory_store=self.memory_store,
            read_model_builder=self.read_model,
            artifact_writer=self.artifact_writer,
            safety_scanner=self.safety_scanner,
            db_state_probe=self.db_probe,
        )


def _run(harness: _Harness | None = None, **request_overrides: object):
    harness = harness or _Harness()
    result = AiSandboxShadowLoopService().run(
        request=_request(**request_overrides),
        ports=harness.ports,
    )
    return result, harness


def test_valid_fake_two_round_run_completes_with_max_rounds_reached() -> None:
    result, _ = _run()

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.MAX_ROUNDS_REACHED
    assert result.run_result.rounds_completed == 2
    assert result.run_result.status.value == "completed"


def test_actor_order_is_keeper_then_players_for_every_round() -> None:
    result, _ = _run()

    assert [step.actor_id for step in result.run_result.actor_steps] == [
        "keeper",
        "ai-investigator-1",
        "ai-investigator-2",
        "keeper",
        "ai-investigator-1",
        "ai-investigator-2",
    ]


def test_visible_summary_port_called_for_each_actor_each_round() -> None:
    _, harness = _run()

    assert len(harness.visible_summary.calls) == 6


def test_dry_run_client_port_called_for_each_actor_each_round() -> None:
    _, harness = _run()

    assert len(harness.dry_run.calls) == 6


def test_synthetic_memory_appended_for_each_completed_actor_step() -> None:
    _, harness = _run()

    assert len(harness.memory_store.append_calls) == 6


def test_read_model_port_called_once_after_loop() -> None:
    _, harness = _run()

    assert len(harness.read_model.calls) == 1


def test_artifact_writer_called_once() -> None:
    _, harness = _run()

    assert len(harness.artifact_writer.calls) == 1


def test_db_pre_post_unchanged_yields_db_unchanged_true() -> None:
    result, harness = _run()

    assert len(harness.db_probe.calls) == 2
    assert result.run_result.db_unchanged is True


def test_db_post_mutation_stops_db_mutation_detected() -> None:
    result, _ = _run(_Harness(db_probe=_FakeDbProbe(mutate_post=True)))

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.DB_MUTATION_DETECTED
    assert result.run_result.db_unchanged is False


def test_missing_actor_from_context_loader_stops_actor_missing() -> None:
    result, _ = _run(
        _Harness(context_loader=_FakeContextLoader(missing_actor="keeper"))
    )

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.ACTOR_MISSING


def test_state_version_mismatch_stops_state_version_mismatch() -> None:
    result, _ = _run(
        _Harness(context_loader=_FakeContextLoader(state_mismatch_actor="keeper"))
    )

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.STATE_VERSION_MISMATCH


def test_visible_summary_stale_stops_visible_summary_stale() -> None:
    result, _ = _run(
        _Harness(visible_summary=_FakeVisibleSummaryBuilder(stale_actor="keeper"))
    )

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.VISIBLE_SUMMARY_STALE


def test_provider_error_stops_provider_error() -> None:
    result, _ = _run(
        _Harness(dry_run=_FakeDryRunClient(provider_error_actor="keeper"))
    )

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.PROVIDER_ERROR


def test_timeout_stops_timeout() -> None:
    result, _ = _run(_Harness(dry_run=_FakeDryRunClient(timeout_actor="keeper")))

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.TIMEOUT


def test_collector_validation_rejected_stops_validation_rejected() -> None:
    result, _ = _run(
        _Harness(collector=_FakeCollector(validation_rejected_actor="keeper"))
    )

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.VALIDATION_REJECTED


def test_safety_scanner_unsafe_stops_safety_stop() -> None:
    result, _ = _run(
        _Harness(safety_scanner=_FakeSafetyScanner(unsafe_actor="keeper"))
    )

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.SAFETY_STOP


def test_memory_budget_exhausted_stops_shadow_memory_budget_exhausted() -> None:
    result, _ = _run(
        _Harness(memory_store=_FakeMemoryStore(budget_exhausted_actor="keeper"))
    )

    assert result.run_result.stop_reason == (
        AiSandboxShadowLoopStopReason.SHADOW_MEMORY_BUDGET_EXHAUSTED
    )


def test_repeated_action_detector_stops_repeated_action_loop() -> None:
    result, _ = _run(_Harness(collector=_FakeCollector(repeated_actions=True)))

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.REPEATED_ACTION_LOOP


def test_combat_or_san_detector_stops_combat_or_san_required() -> None:
    result, _ = _run(_Harness(collector=_FakeCollector(combat_actor="keeper")))

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.COMBAT_OR_SAN_REQUIRED


def test_no_later_actor_calls_after_safety_stop() -> None:
    result, harness = _run(
        _Harness(safety_scanner=_FakeSafetyScanner(unsafe_actor="keeper"))
    )

    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.SAFETY_STOP
    assert harness.context_loader.calls == [("session-shadow-loop", "keeper", 2)]
    assert harness.dry_run.calls == [("keeper", 1)]


def test_result_always_canonical_state_mutated_false() -> None:
    result, _ = _run()

    assert result.run_result.canonical_state_mutated is False


def test_result_always_not_authoritative_true() -> None:
    result, _ = _run()

    assert result.run_result.not_authoritative is True


def test_result_requires_human_review_true() -> None:
    result, _ = _run()

    assert result.run_result.requires_human_review is True


def test_trace_contains_stop_reason_and_round_actor_statuses() -> None:
    result, _ = _run()
    payload = result.trace.to_payload()

    assert payload["stop_reason"] == "max_rounds_reached"
    assert "round:1:start" in payload["events"]
    assert "actor:1:keeper:completed" in payload["events"]


def test_trace_excludes_raw_provider_output() -> None:
    result, _ = _run(_Harness(dry_run=_FakeDryRunClient(include_raw_marker=True)))
    payload = str(result.trace.to_payload())

    assert "raw_model_output" not in payload


def test_trace_excludes_raw_context_model_provider_markers() -> None:
    result, _ = _run()
    payload = str(result.trace.to_payload())

    assert "raw_context" not in payload
    assert "raw_model_output" not in payload
    assert "raw_provider_envelope" not in payload


def test_artifact_manifest_contains_expected_targets() -> None:
    result, _ = _run()
    manifest = result.run_result.artifact_manifest

    assert manifest.read_model_json.endswith("shadow-loop-read-model.json")
    assert manifest.preview_markdown.endswith("shadow-loop-preview.md")
    assert manifest.report_html.endswith("shadow-loop-report.html")
    assert manifest.smoke_json.endswith("shadow-loop-smoke.json")
    assert manifest.run_summary_markdown.endswith("shadow-loop-run-summary.md")


def test_invalid_request_returns_validation_without_calling_ports() -> None:
    result, harness = _run(max_rounds=0)

    assert result.plan.validation.is_valid is False
    assert result.run_result.stop_reason == AiSandboxShadowLoopStopReason.VALIDATION_REJECTED
    assert harness.context_loader.calls == []
    assert harness.dry_run.calls == []
    assert harness.artifact_writer.calls == []


def test_service_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_shadow_loop_service.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_service_has_no_provider_shim_or_model_import() -> None:
    source = Path(ai_sandbox_shadow_loop_service.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_service_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_shadow_loop_service.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.lower()
    assert "table_loop_service" not in source.lower()
