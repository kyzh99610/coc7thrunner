from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from coc_runner.application import ai_sandbox_one_round_live_shadow_loop_service
from coc_runner.application.ai_provider_contracts import stable_json_dumps
from coc_runner.application.ai_sandbox_live_artifact_adapter import (
    AiSandboxLiveArtifactAdapter,
)
from coc_runner.application.ai_sandbox_live_collector_adapter import (
    AiSandboxLiveCollectorAdapter,
    AiSandboxLiveCollectorInput,
)
from coc_runner.application.ai_sandbox_live_db_probe_adapter import (
    AiSandboxLiveDbProbeAdapter,
    AiSandboxLiveDbProbeTarget,
    build_read_only_sqlite_uri,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunClientAdapter,
    AiSandboxLiveDryRunHttpResponse,
    AiSandboxLiveDryRunTransportTimeout,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveCollectedProposal,
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveSyntheticMemoryDigest,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_live_visible_summary_adapter import (
    AiSandboxLiveVisibleSummaryExportResult,
    AiSandboxLiveVisibleSummaryValidationResult,
)
from coc_runner.application.ai_sandbox_one_round_live_shadow_loop_service import (
    AiSandboxOneRoundDbProbeSnapshotRef,
    AiSandboxOneRoundLiveShadowLoopAdapters,
    AiSandboxOneRoundLiveShadowLoopRequest,
    AiSandboxOneRoundLiveShadowLoopService,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


SESSION_ID = "session-realish-localhost-smoke"
BASE_STATE_VERSION = 1
RAW_PROVIDER_BODY = "RAW PROVIDER BODY private_notes raw_model_output raw_context"
FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
    "execute_directly",
    "mutate_state",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "autonomous campaign",
    "production ai enabled",
)


class RealDbProbeOneRoundAdapter:
    def __init__(self, *, mutate_on_post: bool = False) -> None:
        self._probe = AiSandboxLiveDbProbeAdapter()
        self._mutate_on_post = mutate_on_post
        self.read_only_uris: list[str] = []

    def snapshot(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        phase: str,
    ) -> AiSandboxOneRoundDbProbeSnapshotRef:
        self.read_only_uris.append(build_read_only_sqlite_uri(request.db_url))
        if phase == "post" and self._mutate_on_post:
            _mutate_tmp_session_db(request.db_url)

        result = self._probe.try_snapshot(
            AiSandboxLiveDbProbeTarget.build(
                db_url=request.db_url,
                session_id=request.session_id,
                expected_state_version=request.base_state_version,
            )
        )
        if not result.ok or result.snapshot is None:
            return AiSandboxOneRoundDbProbeSnapshotRef.failure(
                session_id=request.session_id,
                error_code=result.error_code or "db_probe_query_failed",
            )
        snapshot = result.snapshot
        if not snapshot.session_exists:
            return AiSandboxOneRoundDbProbeSnapshotRef.failure(
                session_id=request.session_id,
                error_code="session_missing",
            )
        return AiSandboxOneRoundDbProbeSnapshotRef(
            session_id=snapshot.session_id,
            state_version=snapshot.state_version,
            draft_count=snapshot.draft_count,
            reviewed_count=snapshot.reviewed_count,
            authoritative_count=snapshot.authoritative_count,
            fingerprint=snapshot.fingerprint,
            metadata=snapshot.to_log_metadata(),
        )


class FakeVisibleSummaryAdapter:
    def __init__(self) -> None:
        self.seen_digests: dict[str, str] = {}

    def export_visible_summary(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        synthetic_memory_digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> AiSandboxLiveVisibleSummaryExportResult:
        self.seen_digests[actor_id] = synthetic_memory_digest.memory_fingerprint
        ref = AiSandboxLiveVisibleSummaryRef(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            state_version=request.base_state_version,
            context_fingerprint=f"context-{actor_id}",
            summary_fingerprint=f"summary-{actor_id}",
            synthetic_memory_fingerprint=synthetic_memory_digest.memory_fingerprint,
            log_metadata={
                "session_id": request.session_id,
                "actor_id": actor_id,
                "role": role.value,
                "round_index": str(round_index),
                "state_version": str(request.base_state_version),
                "context_fingerprint": f"context-{actor_id}",
                "summary_fingerprint": f"summary-{actor_id}",
                "synthetic_memory_fingerprint": synthetic_memory_digest.memory_fingerprint,
            },
        )
        return AiSandboxLiveVisibleSummaryExportResult(
            ok=True,
            visible_summary_ref=ref,
            validation=AiSandboxLiveVisibleSummaryValidationResult(
                is_valid=True,
                errors=(),
                policy_decision="allow_fake_visible_summary",
            ),
            summary=None,
            source_scope=("phase16t-fake-visible-summary",),
            length=64,
        )


class MockedLocalhostTransport:
    def __init__(
        self,
        *,
        responses_by_actor: Mapping[str, AiSandboxLiveDryRunHttpResponse] | None = None,
        timeout_actors: set[str] | None = None,
    ) -> None:
        self._responses_by_actor = dict(responses_by_actor or {})
        self._timeout_actors = set(timeout_actors or set())
        self.calls: list[tuple[str, str, int]] = []

    def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        timeout_seconds: int,
    ) -> AiSandboxLiveDryRunHttpResponse:
        actor_id = str(payload.get("actor_id", "unknown"))
        self.calls.append((url, actor_id, timeout_seconds))
        if actor_id in self._timeout_actors:
            raise AiSandboxLiveDryRunTransportTimeout()
        if actor_id in self._responses_by_actor:
            return self._responses_by_actor[actor_id]
        return AiSandboxLiveDryRunHttpResponse(
            status_code=200,
            json_body=_realish_response(
                actor_id=actor_id,
                role=str(payload.get("role", "player")),
                context_fingerprint=str(
                    _mapping(payload.get("visible_summary")).get("context_fingerprint")
                ),
                summary_fingerprint=str(
                    _mapping(payload.get("visible_summary")).get("summary_fingerprint")
                ),
            ),
            text_body=RAW_PROVIDER_BODY,
            elapsed_ms=18,
        )

    def call_count_for(self, actor_id: str) -> int:
        return sum(1 for _, seen_actor, _ in self.calls if seen_actor == actor_id)


class RealCollectorOneRoundAdapter:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self._collector = AiSandboxLiveCollectorAdapter()

    def collect(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        dry_run_result: Any,
    ) -> Any:
        self.calls.append(actor_id)
        return self._collector.collect(
            AiSandboxLiveCollectorInput.from_dry_run_result(
                dry_run_result,
                session_id=request.session_id,
                actor_id=actor_id,
                role=role,
                round_index=round_index,
            )
        )


class FakeSyntheticMemoryAdapter:
    def __init__(self) -> None:
        self._digest = _digest("memory-initial", visible_public_count=0)

    @property
    def initial_digest(self) -> AiSandboxLiveSyntheticMemoryDigest:
        return self._digest

    def append_proposal(
        self,
        proposal: AiSandboxLiveCollectedProposal,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        count = self._digest.visible_public_count + 1
        self._digest = _digest(
            f"memory-after-{proposal.actor_id}",
            visible_public_count=count,
        )
        return self._digest


def test_success_path_uses_real_db_probe_and_real_dry_run_client_with_mocked_transport(tmp_path: Path) -> None:
    service, request, db_probe, _, transport, collector = _service(tmp_path)

    result = service.run(request)

    assert result.success is True
    assert result.stop_reason == "max_rounds_reached"
    assert len(db_probe.read_only_uris) == 2
    assert all("mode=ro" in uri for uri in db_probe.read_only_uris)
    assert transport.call_count_for("keeper") == 1
    assert transport.call_count_for("ai-investigator-1") == 1
    assert collector.calls == ["keeper", "ai-investigator-1"]


def test_success_path_completes_max_rounds_and_db_unchanged(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)

    assert result.stop_reason == "max_rounds_reached"
    assert result.db_unchanged is True
    assert result.canonical_state_mutated is False
    assert result.not_authoritative is True
    assert result.requires_human_review is True


def test_call_order_matches_one_round_service_contract(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)

    assert result.trace.adapter_call_order == (
        "db_pre",
        "keeper_visible",
        "keeper_dry_run",
        "keeper_collect",
        "memory_append_keeper",
        "player_visible",
        "player_dry_run",
        "player_collect",
        "memory_append_player",
        "db_post",
        "artifact_write",
    )


def test_player_visible_summary_receives_keeper_synthetic_memory_digest(tmp_path: Path) -> None:
    service, request, _, visible, _, _ = _service(tmp_path)

    service.run(request)

    assert visible.seen_digests["keeper"] == "memory-initial"
    assert visible.seen_digests["ai-investigator-1"] == "memory-after-keeper"


def test_real_artifact_adapter_writes_five_artifacts_to_tmp_path(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)
    output_dir = Path(request.output_dir)

    assert result.artifact_result is not None
    assert result.artifact_result.success is True
    assert (output_dir / "live-shadow-loop-read-model.json").exists()
    assert (output_dir / "live-shadow-loop-preview.md").exists()
    assert (output_dir / "live-shadow-loop-report.html").exists()
    assert (output_dir / "live-shadow-loop-run-summary.md").exists()
    assert (output_dir / "live-shadow-loop-smoke-placeholder.json").exists()


def test_artifacts_include_mocked_localhost_and_shadow_boundaries(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    service.run(request)
    text = _artifact_text(Path(request.output_dir)).casefold()

    assert "real localhost mocked" in text
    assert "copied db" in text
    assert "not authoritative" in text
    assert "no db write" in text
    assert "no model call" in text
    assert "no auto approve" in text
    assert "no table-loop" in text


def test_artifacts_and_trace_exclude_raw_provider_body(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)

    _assert_no_raw_or_secret_text(
        _artifact_text(Path(request.output_dir)),
        result.to_log_metadata(),
    )


def test_keeper_provider_error_skips_player_and_still_writes_artifact(tmp_path: Path) -> None:
    service, request, _, _, transport, _ = _service(
        tmp_path,
        responses_by_actor={
            "keeper": AiSandboxLiveDryRunHttpResponse(
                status_code=500,
                json_body={"error": "provider unavailable"},
                text_body=RAW_PROVIDER_BODY,
                error_code="localhost_http_500",
            )
        },
    )

    result = service.run(request)

    assert result.stop_reason == "provider_error"
    assert transport.call_count_for("keeper") == 1
    assert transport.call_count_for("ai-investigator-1") == 0
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")
    assert result.artifact_result is not None
    _assert_no_raw_or_secret_text(_artifact_text(Path(request.output_dir)), result.to_log_metadata())


def test_keeper_timeout_skips_player_and_still_writes_artifact(tmp_path: Path) -> None:
    service, request, _, _, transport, _ = _service(tmp_path, timeout_actors={"keeper"})

    result = service.run(request)

    assert result.stop_reason == "timeout"
    assert transport.call_count_for("keeper") == 1
    assert transport.call_count_for("ai-investigator-1") == 0
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_player_provider_error_still_runs_db_post_and_artifact(tmp_path: Path) -> None:
    service, request, _, _, transport, _ = _service(
        tmp_path,
        responses_by_actor={
            "ai-investigator-1": AiSandboxLiveDryRunHttpResponse(
                status_code=503,
                json_body={"error": "player provider unavailable"},
                text_body=RAW_PROVIDER_BODY,
                error_code="localhost_http_503",
            )
        },
    )

    result = service.run(request)

    assert result.stop_reason == "provider_error"
    assert transport.call_count_for("keeper") == 1
    assert transport.call_count_for("ai-investigator-1") == 1
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_missing_json_fails_closed_and_writes_safe_artifact(tmp_path: Path) -> None:
    service, request, _, _, transport, _ = _service(
        tmp_path,
        responses_by_actor={
            "keeper": AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body=None,
                text_body=RAW_PROVIDER_BODY,
            )
        },
    )

    result = service.run(request)

    assert result.stop_reason == "validation_rejected"
    assert transport.call_count_for("keeper") == 1
    assert transport.call_count_for("ai-investigator-1") == 0
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")
    _assert_no_raw_or_secret_text(_artifact_text(Path(request.output_dir)), result.to_log_metadata())


def test_unsafe_marker_from_mocked_transport_maps_safety_stop_without_artifact_leak(tmp_path: Path) -> None:
    service, request, _, _, transport, _ = _service(
        tmp_path,
        responses_by_actor={
            "keeper": AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body=_realish_response(
                    actor_id="keeper",
                    role="keeper",
                    context_fingerprint="context-keeper",
                    summary_fingerprint="summary-keeper",
                    proposal={"summary": "raw_model_output private_notes"},
                ),
                text_body=RAW_PROVIDER_BODY,
            )
        },
    )

    result = service.run(request)

    assert result.stop_reason == "safety_stop"
    assert transport.call_count_for("keeper") == 1
    assert transport.call_count_for("ai-investigator-1") == 0
    _assert_no_raw_or_secret_text(_artifact_text(Path(request.output_dir)), result.to_log_metadata())


def test_collector_validation_failure_maps_fail_closed(tmp_path: Path) -> None:
    service, request, _, _, transport, _ = _service(
        tmp_path,
        responses_by_actor={
            "keeper": AiSandboxLiveDryRunHttpResponse(
                status_code=200,
                json_body=_realish_response(
                    actor_id="keeper",
                    role="keeper",
                    context_fingerprint="context-keeper",
                    summary_fingerprint="summary-keeper",
                    proposal=None,
                ),
            )
        },
    )

    result = service.run(request)

    assert result.stop_reason == "validation_rejected"
    assert transport.call_count_for("keeper") == 1
    assert transport.call_count_for("ai-investigator-1") == 0
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")


def test_db_post_mutation_maps_db_mutation_detected(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path, mutate_on_post=True)

    result = service.run(request)
    read_model = json.loads((Path(request.output_dir) / "live-shadow-loop-read-model.json").read_text(encoding="utf-8"))

    assert result.stop_reason == "db_mutation_detected"
    assert result.db_unchanged is False
    assert read_model["stop_reason"] == "db_mutation_detected"


def test_no_retries_on_success_or_failure(tmp_path: Path) -> None:
    success_service, success_request, _, _, success_transport, _ = _service(tmp_path / "success")
    failure_service, failure_request, _, _, failure_transport, _ = _service(
        tmp_path / "failure",
        responses_by_actor={
            "keeper": AiSandboxLiveDryRunHttpResponse(
                status_code=500,
                json_body={"error": "down"},
                error_code="localhost_http_500",
            )
        },
    )

    success_service.run(success_request)
    failure_service.run(failure_request)

    assert success_transport.call_count_for("keeper") == 1
    assert success_transport.call_count_for("ai-investigator-1") == 1
    assert failure_transport.call_count_for("keeper") == 1
    assert failure_transport.call_count_for("ai-investigator-1") == 0


def test_no_data_coc_runner_db_path_appears(tmp_path: Path) -> None:
    service, request, _, _, _, _ = _service(tmp_path)

    result = service.run(request)
    text = (_artifact_text(Path(request.output_dir)) + stable_json_dumps(result.to_log_metadata())).replace("\\", "/").casefold()

    assert "data/coc_runner.db" not in text
    assert "coc_runner.db" not in text


def test_service_level_mocked_localhost_test_has_no_forbidden_runtime_imports() -> None:
    source = Path(__file__).read_text(encoding="utf-8")
    service_source = Path(ai_sandbox_one_round_live_shadow_loop_service.__file__).read_text(encoding="utf-8")
    combined = f"{source}\n{service_source}".casefold()

    forbidden = (
        "Session" + "Service",
        "repo" + "sitory",
        "local_provider" + "_generate_shim",
        "Provider" + "ModelAgent",
        "Ai" + "ModelOutputAdapter",
        "table_loop" + "_service",
        "fast" + "api",
        "elec" + "tron",
        "lla" + "ma",
        "ol" + "lama",
        "requ" + "ests",
        "http" + ".client",
        "sock" + "et",
    )
    for marker in forbidden:
        assert marker.casefold() not in combined


def _service(
    tmp_path: Path,
    *,
    responses_by_actor: Mapping[str, AiSandboxLiveDryRunHttpResponse] | None = None,
    timeout_actors: set[str] | None = None,
    mutate_on_post: bool = False,
) -> tuple[
    AiSandboxOneRoundLiveShadowLoopService,
    AiSandboxOneRoundLiveShadowLoopRequest,
    RealDbProbeOneRoundAdapter,
    FakeVisibleSummaryAdapter,
    MockedLocalhostTransport,
    RealCollectorOneRoundAdapter,
]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "copied-session.db"
    _write_session_db(db_path)
    db_probe = RealDbProbeOneRoundAdapter(mutate_on_post=mutate_on_post)
    visible = FakeVisibleSummaryAdapter()
    transport = MockedLocalhostTransport(
        responses_by_actor=responses_by_actor,
        timeout_actors=timeout_actors,
    )
    collector = RealCollectorOneRoundAdapter()
    service = AiSandboxOneRoundLiveShadowLoopService(
        AiSandboxOneRoundLiveShadowLoopAdapters(
            db_probe_adapter=db_probe,
            visible_summary_adapter=visible,
            dry_run_client_adapter=AiSandboxLiveDryRunClientAdapter(transport),
            collector_adapter=collector,
            synthetic_memory_adapter=FakeSyntheticMemoryAdapter(),
            artifact_adapter=AiSandboxLiveArtifactAdapter(),
        )
    )
    request = AiSandboxOneRoundLiveShadowLoopRequest.build(
        db_url=f"sqlite:///{db_path.as_posix()}",
        session_id=SESSION_ID,
        keeper_actor_id="keeper",
        player_actor_id="ai-investigator-1",
        base_state_version=BASE_STATE_VERSION,
        base_url="http://127.0.0.1:11500/generate",
        timeout_seconds=20,
        output_dir=str(tmp_path / "artifacts"),
        shadow_preview_ack=True,
        drift_warning_ack=True,
        allow_localhost_provider=True,
        dry_run_only=True,
        no_auto_approve=True,
        no_table_loop=True,
        no_review_enqueue=True,
        max_rounds=1,
        scenario_title="AI Sandbox real localhost mocked copied DB smoke",
        scene_label="real localhost mocked / copied DB / one-round",
        metadata={"mode": "mocked-localhost-service-test"},
    )
    return service, request, db_probe, visible, transport, collector


def _write_session_db(path: Path) -> None:
    payload = {
        "session_id": SESSION_ID,
        "state_version": BASE_STATE_VERSION,
        "draft_actions": [],
        "reviewed_actions": [],
        "authoritative_actions": [],
        "scene": "safe tmp copied fixture",
    }
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE sessions (session_id TEXT PRIMARY KEY, current_version INTEGER NOT NULL, session_json TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO sessions (session_id, current_version, session_json) VALUES (?, ?, ?)",
            (SESSION_ID, BASE_STATE_VERSION, json.dumps(payload, ensure_ascii=False, sort_keys=True)),
        )


def _mutate_tmp_session_db(db_url: str) -> None:
    path = Path(db_url.removeprefix("sqlite:///"))
    with sqlite3.connect(path) as connection:
        row = connection.execute(
            "SELECT session_json FROM sessions WHERE session_id = ?",
            (SESSION_ID,),
        ).fetchone()
        payload = json.loads(str(row[0]))
        payload["draft_actions"] = [{"id": "phase16t-external-mutation"}]
        connection.execute(
            "UPDATE sessions SET session_json = ? WHERE session_id = ?",
            (json.dumps(payload, ensure_ascii=False, sort_keys=True), SESSION_ID),
        )


def _realish_response(
    *,
    actor_id: str,
    role: str,
    context_fingerprint: str,
    summary_fingerprint: str,
    proposal: Mapping[str, Any] | None = ...,
) -> dict[str, Any]:
    default_proposal = {
        "kind": "keeper_prompt" if role == "keeper" else "player_intent",
        "summary": (
            "Keeper proposes a cautious visible prompt for the copied DB smoke."
            if role == "keeper"
            else "Player proposes a cautious investigation intent for the copied DB smoke."
        ),
        "rationale": "Non-authoritative, artifact-only, and waits for human review.",
        "actions": [
            {
                "label": "Describe visible room details" if role == "keeper" else "Inspect visible ledger",
                "intent": "observe",
                "target": "public scene",
            }
        ],
    }
    payload: dict[str, Any] = {
        "result_status": "dry_run_valid",
        "session_id": SESSION_ID,
        "actor_id": actor_id,
        "role": role,
        "proposal": default_proposal if proposal is ... else proposal,
        "validation": {"is_valid": True, "warnings": []},
        "trace": {
            "result_status": "dry_run_valid",
            "state_version_before": BASE_STATE_VERSION,
            "state_version_after": BASE_STATE_VERSION,
            "canonical_state_mutated": False,
            "context_fingerprint": context_fingerprint,
            "visible_summary_fingerprint": summary_fingerprint,
            "proposal_fingerprint": f"proposal-{actor_id}",
        },
        "provider_error": None,
        "canonical_state_mutated": False,
    }
    if proposal is None:
        payload.pop("proposal")
    return payload


def _digest(
    memory_fingerprint: str,
    *,
    visible_public_count: int,
) -> AiSandboxLiveSyntheticMemoryDigest:
    return AiSandboxLiveSyntheticMemoryDigest(
        memory_fingerprint=memory_fingerprint,
        visible_public_count=visible_public_count,
        keeper_only_count=0,
        actor_private_count=0,
        character_count=visible_public_count,
        budget_remaining=24,
        drift_risk_level="low",
        log_metadata={"status": "ok"},
    )


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _artifact_text(output_dir: Path) -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in output_dir.glob("live-shadow-loop-*")
        if path.is_file() and path.suffix in {".json", ".md", ".html"}
    )


def _assert_no_raw_or_secret_text(*values: object) -> None:
    text = _strip_allowed_boundary_phrases(stable_json_dumps(values).casefold())
    for marker in FORBIDDEN_MARKERS:
        assert marker not in text
    assert RAW_PROVIDER_BODY.casefold() not in text
    assert "raw provider body" not in text


def _strip_allowed_boundary_phrases(text: str) -> str:
    normalized = text
    for phrase in (
        "no_auto_approve",
        "no auto approve",
        "no-auto-approve",
        "no_table_loop",
        "no table-loop",
        "no table loop",
        "no-table-loop",
    ):
        normalized = normalized.replace(phrase, "")
    return normalized
