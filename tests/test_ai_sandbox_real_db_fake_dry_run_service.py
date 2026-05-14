from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from coc_runner.application import (
    ai_sandbox_live_db_probe_adapter,
    ai_sandbox_one_round_live_shadow_loop_service,
)
from coc_runner.application.ai_sandbox_live_artifact_adapter import (
    AiSandboxLiveArtifactAdapter,
)
from coc_runner.application.ai_sandbox_live_collector_adapter import (
    AiSandboxLiveCollectorResult,
    AiSandboxLiveCollectorValidationResult,
    AiSandboxLiveCollectorViolation,
)
from coc_runner.application.ai_sandbox_live_db_probe_adapter import (
    AiSandboxLiveDbProbeAdapter,
    AiSandboxLiveDbProbeTarget,
    build_read_only_sqlite_uri,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    AiSandboxLiveDryRunClientResult,
    AiSandboxLiveDryRunClientValidationResult,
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
    AiSandboxLiveVisibleSummaryViolation,
)
from coc_runner.application.ai_sandbox_one_round_live_shadow_loop_service import (
    AiSandboxOneRoundDbProbeSnapshotRef,
    AiSandboxOneRoundLiveShadowLoopAdapters,
    AiSandboxOneRoundLiveShadowLoopRequest,
    AiSandboxOneRoundLiveShadowLoopService,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


SESSION_ID = "session-real-db-fake-dry-run"
BASE_STATE_VERSION = 7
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
    def __init__(
        self,
        *,
        mutate_on_post: bool = False,
    ) -> None:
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
        if (snapshot.metadata or {}).get("status") == "state_version_mismatch":
            return AiSandboxOneRoundDbProbeSnapshotRef.failure(
                session_id=request.session_id,
                error_code="state_version_mismatch",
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
    def __init__(
        self,
        *,
        fail_role: AiSandboxActorRole | None = None,
    ) -> None:
        self._fail_role = fail_role
        self.seen: list[tuple[str, str]] = []

    def export_visible_summary(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        synthetic_memory_digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> AiSandboxLiveVisibleSummaryExportResult:
        self.seen.append((actor_id, synthetic_memory_digest.memory_fingerprint))
        if role == self._fail_role:
            return AiSandboxLiveVisibleSummaryExportResult(
                ok=False,
                visible_summary_ref=None,
                validation=AiSandboxLiveVisibleSummaryValidationResult(
                    is_valid=False,
                    errors=(
                        AiSandboxLiveVisibleSummaryViolation(
                            code="visible_summary_stale",
                            message="fake stale visible summary",
                            field="visible_summary",
                        ),
                    ),
                    policy_decision="reject_stale_visible_summary",
                ),
            )
        ref = AiSandboxLiveVisibleSummaryRef(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            state_version=request.base_state_version,
            context_fingerprint=f"context-{actor_id}",
            summary_fingerprint=f"summary-{actor_id}",
            synthetic_memory_fingerprint=synthetic_memory_digest.memory_fingerprint,
            log_metadata={
                "actor_id": actor_id,
                "role": role.value,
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
            source_scope=("phase16m-fake-visible-summary",),
            length=48,
        )


class FakeDryRunClientAdapter:
    def __init__(
        self,
        *,
        status_by_role: dict[AiSandboxActorRole, AiSandboxLiveDryRunStatus] | None = None,
    ) -> None:
        self._status_by_role = status_by_role or {}
        self.call_count = 0

    def run_dry_run(self, request: Any) -> AiSandboxLiveDryRunClientResult:
        self.call_count += 1
        status = self._status_by_role.get(request.role, AiSandboxLiveDryRunStatus.COMPLETED)
        sanitized_result = {
            "result_status": "dry_run_valid",
            "proposal": {
                "kind": "investigate",
                "summary": f"{request.actor_id} fake sanitized proposal.",
                "rationale": "Artifact-only and not authoritative.",
            },
            "trace": {
                "state_version_before": request.visible_summary_ref.state_version,
                "state_version_after": request.visible_summary_ref.state_version,
                "canonical_state_mutated": False,
            },
        }
        return AiSandboxLiveDryRunClientResult(
            status=status,
            sanitized_result=sanitized_result,
            validation=AiSandboxLiveDryRunClientValidationResult(
                is_valid=status == AiSandboxLiveDryRunStatus.COMPLETED,
                errors=(),
                policy_decision="allow_fake_dry_run" if status == AiSandboxLiveDryRunStatus.COMPLETED else "reject",
            ),
            provider_error_code=None if status == AiSandboxLiveDryRunStatus.COMPLETED else status.value,
            elapsed_ms=9,
            proposal_fingerprint=f"proposal-{request.actor_id}",
            state_version=request.visible_summary_ref.state_version,
            context_fingerprint=request.visible_summary_ref.context_fingerprint,
            summary_fingerprint=request.visible_summary_ref.summary_fingerprint,
            synthetic_memory_fingerprint=request.visible_summary_ref.synthetic_memory_fingerprint,
            log_metadata={"transport": "fake", "no_retry": True},
        )


class FakeCollectorAdapter:
    def __init__(
        self,
        *,
        fail_role: AiSandboxActorRole | None = None,
    ) -> None:
        self._fail_role = fail_role

    def collect(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        dry_run_result: AiSandboxLiveDryRunClientResult,
    ) -> AiSandboxLiveCollectorResult:
        if role == self._fail_role:
            return AiSandboxLiveCollectorResult(
                status=AiSandboxLiveDryRunStatus.VALIDATION_REJECTED,
                validation=AiSandboxLiveCollectorValidationResult(
                    is_valid=False,
                    errors=(
                        AiSandboxLiveCollectorViolation(
                            code="collector_mismatch",
                            message="fake collector mismatch",
                            field="sanitized_result",
                        ),
                    ),
                    policy_decision="collector_mismatch",
                ),
                collected_proposal=None,
                state_version=dry_run_result.state_version,
                context_fingerprint=dry_run_result.context_fingerprint,
                summary_fingerprint=dry_run_result.summary_fingerprint,
                synthetic_memory_fingerprint=dry_run_result.synthetic_memory_fingerprint,
            )
        proposal = AiSandboxLiveCollectedProposal(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            summary=f"{actor_id} fake collected proposal.",
            action_label="inspect_visible_ledger",
            rationale_summary="Non-authoritative and requires human review.",
            proposal_fingerprint=dry_run_result.proposal_fingerprint or f"proposal-{actor_id}",
            validation_status="valid",
            warnings=(),
        )
        return AiSandboxLiveCollectorResult(
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            validation=AiSandboxLiveCollectorValidationResult(
                is_valid=True,
                errors=(),
                policy_decision="allow_fake_collector_input",
            ),
            collected_proposal=proposal,
            elapsed_ms=dry_run_result.elapsed_ms,
            proposal_fingerprint=proposal.proposal_fingerprint,
            state_version=dry_run_result.state_version,
            context_fingerprint=dry_run_result.context_fingerprint,
            summary_fingerprint=dry_run_result.summary_fingerprint,
            synthetic_memory_fingerprint=dry_run_result.synthetic_memory_fingerprint,
            log_metadata={
                "actor_id": actor_id,
                "role": role.value,
                "proposal_kind": "investigate",
                "validation_status": "valid",
            },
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
        self._digest = _digest(
            f"memory-after-{proposal.actor_id}",
            visible_public_count=1,
        )
        return self._digest


def test_success_path_uses_real_db_probe_pre_post_from_tmp_sqlite_fixture(tmp_path: Path) -> None:
    service, request, db_probe, _, dry_run = _service(tmp_path)

    result = service.run(request)

    assert result.success is True
    assert result.stop_reason == "max_rounds_reached"
    assert result.db_unchanged is True
    assert result.trace.adapter_call_order[0] == "db_pre"
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")
    assert len(db_probe.read_only_uris) == 2
    assert all("mode=ro" in uri for uri in db_probe.read_only_uris)
    assert dry_run.call_count == 2


def test_success_path_completes_max_rounds_and_writes_artifacts_to_tmp_path(tmp_path: Path) -> None:
    service, request, _, _, _ = _service(tmp_path)

    result = service.run(request)

    assert result.stop_reason == "max_rounds_reached"
    assert result.artifact_result is not None
    assert result.artifact_result.success is True
    assert (Path(request.output_dir) / "live-shadow-loop-read-model.json").exists()
    assert (Path(request.output_dir) / "live-shadow-loop-preview.md").exists()
    assert (Path(request.output_dir) / "live-shadow-loop-report.html").exists()
    assert (Path(request.output_dir) / "live-shadow-loop-run-summary.md").exists()
    assert (Path(request.output_dir) / "live-shadow-loop-smoke-placeholder.json").exists()


def test_artifact_preserves_shadow_boundaries(tmp_path: Path) -> None:
    service, request, _, _, _ = _service(tmp_path)

    result = service.run(request)
    read_model = json.loads((Path(request.output_dir) / "live-shadow-loop-read-model.json").read_text(encoding="utf-8"))
    artifact_text = _artifact_text(Path(request.output_dir))

    assert result.db_unchanged is True
    assert read_model["canonical_state_mutated"] is False
    assert read_model["not_authoritative"] is True
    assert read_model["requires_human_review"] is True
    assert "no DB write" in artifact_text
    assert "no model call" in artifact_text
    assert "no auto approve" in artifact_text
    assert "no table-loop" in artifact_text


def test_missing_session_stops_before_actor_calls(tmp_path: Path) -> None:
    service, request, _, visible, dry_run = _service(
        tmp_path,
        session_id="missing-session",
    )

    result = service.run(request)

    assert result.success is False
    assert result.stop_reason == "session_missing"
    assert result.trace.adapter_call_order == ("db_pre",)
    assert visible.seen == []
    assert dry_run.call_count == 0
    assert result.artifact_result is None


def test_missing_sessions_table_returns_safe_db_failure_and_no_actor_calls(tmp_path: Path) -> None:
    db_path = tmp_path / "missing-table.db"
    with sqlite3.connect(db_path):
        pass
    service, request, _, visible, dry_run = _service(
        tmp_path,
        db_url=_db_url(db_path),
        create_db=False,
    )

    result = service.run(request)

    assert result.stop_reason == "db_probe_query_failed"
    assert result.trace.adapter_call_order == ("db_pre",)
    assert visible.seen == []
    assert dry_run.call_count == 0


def test_malformed_session_json_returns_safe_db_failure(tmp_path: Path) -> None:
    db_path = tmp_path / "malformed.db"
    _write_session_db(db_path, session_json='{"private_notes": "do not leak"')
    service, request, _, visible, dry_run = _service(
        tmp_path,
        db_url=_db_url(db_path),
        create_db=False,
    )

    result = service.run(request)
    text = _metadata_text(result.to_log_metadata())

    assert result.stop_reason == "db_probe_json_invalid"
    assert result.trace.adapter_call_order == ("db_pre",)
    assert visible.seen == []
    assert dry_run.call_count == 0
    assert "session_json" not in text
    assert "private_notes" not in text


def test_db_post_mutation_maps_to_db_mutation_detected(tmp_path: Path) -> None:
    service, request, _, _, _ = _service(tmp_path, mutate_on_post=True)

    result = service.run(request)
    read_model = json.loads((Path(request.output_dir) / "live-shadow-loop-read-model.json").read_text(encoding="utf-8"))

    assert result.stop_reason == "db_mutation_detected"
    assert result.db_unchanged is False
    assert read_model["stop_reason"] == "db_mutation_detected"
    assert read_model["db_unchanged"] is False


def test_keeper_fake_failure_still_runs_db_post_check_and_artifact(tmp_path: Path) -> None:
    service, request, _, _, _ = _service(
        tmp_path,
        visible_fail_role=AiSandboxActorRole.KEEPER,
    )

    result = service.run(request)

    assert result.stop_reason == "visible_summary_stale"
    assert "player_visible" not in result.trace.adapter_call_order
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")
    assert result.artifact_result is not None
    assert result.artifact_result.success is True


def test_player_fake_failure_still_runs_db_post_check_and_artifact(tmp_path: Path) -> None:
    service, request, _, _, _ = _service(
        tmp_path,
        dry_status_by_role={AiSandboxActorRole.PLAYER: AiSandboxLiveDryRunStatus.TIMEOUT},
    )

    result = service.run(request)

    assert result.stop_reason == "timeout"
    assert "player_dry_run" in result.trace.adapter_call_order
    assert result.trace.adapter_call_order[-2:] == ("db_post", "artifact_write")
    assert result.artifact_result is not None
    assert result.artifact_result.success is True


def test_artifact_safe_failure_written_when_possible(tmp_path: Path) -> None:
    service, request, _, _, _ = _service(
        tmp_path,
        collector_fail_role=AiSandboxActorRole.PLAYER,
    )

    result = service.run(request)
    artifact_text = _artifact_text(Path(request.output_dir)).casefold()

    assert result.stop_reason == "collector_mismatch"
    assert result.artifact_result is not None
    assert result.artifact_result.success is True
    assert "collector_mismatch" in artifact_text
    assert "not_authoritative" in artifact_text


def test_no_raw_session_payload_in_trace_or_artifacts(tmp_path: Path) -> None:
    service, request, _, _, _ = _service(tmp_path)

    result = service.run(request)
    text = _metadata_text(result.to_log_metadata()) + _artifact_text(Path(request.output_dir)).casefold()

    assert "session_json" not in text
    assert "draft_actions" not in text
    assert "reviewed_actions" not in text
    assert "authoritative_actions" not in text


def test_no_production_db_path_appears_in_outputs(tmp_path: Path) -> None:
    service, request, _, _, _ = _service(tmp_path)

    result = service.run(request)
    text = _metadata_text(result.to_log_metadata()) + _artifact_text(Path(request.output_dir)).casefold()
    forbidden_path = "data" + "/" + "coc_runner.db"

    assert forbidden_path not in text
    assert "coc_runner.db" not in text


def test_no_real_localhost_provider_call_is_made(tmp_path: Path) -> None:
    service, request, _, _, dry_run = _service(tmp_path)

    service.run(request)

    assert dry_run.call_count == 2
    source = Path(__file__).read_text(encoding="utf-8")
    assert "import " + "urllib" not in source
    assert "from " + "urllib" not in source
    assert "import " + "requests" not in source
    assert "from " + "requests" not in source
    assert "import " + "http.client" not in source
    assert "import " + "socket" not in source


def test_trace_and_artifacts_reject_forbidden_markers(tmp_path: Path) -> None:
    service, request, _, _, _ = _service(tmp_path)

    result = service.run(request)
    text = _strip_allowed_boundary_phrases(
        _metadata_text(result.to_log_metadata()) + _artifact_text(Path(request.output_dir)).casefold()
    )

    for marker in FORBIDDEN_MARKERS:
        assert marker not in text


def test_service_and_probe_do_not_import_forbidden_runtime_boundaries() -> None:
    service_source = Path(ai_sandbox_one_round_live_shadow_loop_service.__file__).read_text(encoding="utf-8")
    db_probe_source = Path(ai_sandbox_live_db_probe_adapter.__file__).read_text(encoding="utf-8")
    combined = f"{service_source}\n{db_probe_source}"

    assert "SessionService" not in combined
    assert "table_loop_service" not in combined
    assert "local_provider_generate_shim" not in combined
    assert "ProviderModelAgent" not in combined
    assert "AiModelOutputAdapter" not in combined
    assert "fastapi" not in combined.lower()
    assert "electron" not in combined.lower()


def _service(
    tmp_path: Path,
    *,
    db_url: str | None = None,
    session_id: str = SESSION_ID,
    create_db: bool = True,
    mutate_on_post: bool = False,
    visible_fail_role: AiSandboxActorRole | None = None,
    dry_status_by_role: dict[AiSandboxActorRole, AiSandboxLiveDryRunStatus] | None = None,
    collector_fail_role: AiSandboxActorRole | None = None,
) -> tuple[
    AiSandboxOneRoundLiveShadowLoopService,
    AiSandboxOneRoundLiveShadowLoopRequest,
    RealDbProbeOneRoundAdapter,
    FakeVisibleSummaryAdapter,
    FakeDryRunClientAdapter,
]:
    db_path = tmp_path / "phase16m-session.db"
    if create_db:
        _write_session_db(db_path, session_id=SESSION_ID)
    db_probe = RealDbProbeOneRoundAdapter(mutate_on_post=mutate_on_post)
    visible = FakeVisibleSummaryAdapter(fail_role=visible_fail_role)
    dry_run = FakeDryRunClientAdapter(status_by_role=dry_status_by_role)
    service = AiSandboxOneRoundLiveShadowLoopService(
        AiSandboxOneRoundLiveShadowLoopAdapters(
            db_probe_adapter=db_probe,
            visible_summary_adapter=visible,
            dry_run_client_adapter=dry_run,
            collector_adapter=FakeCollectorAdapter(fail_role=collector_fail_role),
            synthetic_memory_adapter=FakeSyntheticMemoryAdapter(),
            artifact_adapter=AiSandboxLiveArtifactAdapter(),
        )
    )
    request = AiSandboxOneRoundLiveShadowLoopRequest.build(
        db_url=db_url or _db_url(db_path),
        session_id=session_id,
        keeper_actor_id="keeper",
        player_actor_id="ai-investigator-1",
        base_state_version=BASE_STATE_VERSION,
        base_url="http://127.0.0.1:11500/generate",
        timeout_seconds=30,
        output_dir=str(tmp_path / "artifacts"),
        shadow_preview_ack=True,
        drift_warning_ack=True,
        allow_localhost_provider=True,
        dry_run_only=True,
        no_auto_approve=True,
        no_table_loop=True,
        no_review_enqueue=True,
        max_rounds=1,
        scenario_title="雾港旅店的半真实 DB 探针烟测",
        scene_label="phase16m tmp sqlite fixture",
        metadata={
            "db_probe": "real-read-only",
            "dry_run": "fake",
        },
    )
    return service, request, db_probe, visible, dry_run


def _write_session_db(
    path: Path,
    *,
    session_id: str = SESSION_ID,
    current_version: int = BASE_STATE_VERSION,
    session_json: str | None = None,
) -> None:
    payload = session_json or json.dumps(
        {
            "session_id": session_id,
            "state_version": current_version,
            "draft_actions": [],
            "reviewed_actions": [],
            "authoritative_actions": [],
            "scene": "safe fixture only",
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE sessions (session_id TEXT PRIMARY KEY, current_version INTEGER NOT NULL, session_json TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO sessions (session_id, current_version, session_json) VALUES (?, ?, ?)",
            (session_id, current_version, payload),
        )


def _mutate_tmp_session_db(db_url: str) -> None:
    path = Path(db_url.removeprefix("sqlite:///"))
    with sqlite3.connect(path) as connection:
        row = connection.execute(
            "SELECT session_json FROM sessions WHERE session_id = ?",
            (SESSION_ID,),
        ).fetchone()
        payload = json.loads(str(row[0]))
        payload["draft_actions"] = [{"id": "external-test-mutation"}]
        connection.execute(
            "UPDATE sessions SET session_json = ? WHERE session_id = ?",
            (json.dumps(payload, ensure_ascii=False, sort_keys=True), SESSION_ID),
        )


def _db_url(path: Path) -> str:
    return f"sqlite:///{path}"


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


def _artifact_text(output_dir: Path) -> str:
    chunks: list[str] = []
    for path in output_dir.glob("live-shadow-loop-*"):
        if path.is_file() and path.suffix in {".json", ".md", ".html"}:
            chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


def _metadata_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, default=str).casefold()


def _strip_allowed_boundary_phrases(value: str) -> str:
    return (
        value.replace("no_auto_approve", "")
        .replace("no auto approve", "")
        .replace("no_table_loop", "")
        .replace("no table-loop", "")
    )
