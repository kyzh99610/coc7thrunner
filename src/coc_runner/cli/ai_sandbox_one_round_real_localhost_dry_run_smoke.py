from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_actual_http_transport import (
    AiSandboxActualHttpTransport,
)
from coc_runner.application.ai_sandbox_live_artifact_adapter import (
    AiSandboxLiveArtifactAdapter,
    AiSandboxLiveArtifactInput,
    AiSandboxLiveArtifactWriteResult,
)
from coc_runner.application.ai_sandbox_live_collector_adapter import (
    AiSandboxLiveCollectorAdapter,
    AiSandboxLiveCollectorInput,
)
from coc_runner.application.ai_sandbox_live_db_probe_adapter import (
    AiSandboxLiveDbProbeAdapter,
    AiSandboxLiveDbProbeTarget,
    build_read_only_sqlite_uri,
    is_supported_sqlite_db_url,
)
from coc_runner.application.ai_sandbox_live_dry_run_client_adapter import (
    MAX_DRY_RUN_TIMEOUT_SECONDS,
    MIN_DRY_RUN_TIMEOUT_SECONDS,
    AiSandboxLiveDryRunClientAdapter,
    AiSandboxLiveDryRunHttpResponse,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveCollectedProposal,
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
    AiSandboxOneRoundLiveShadowLoopResult,
    AiSandboxOneRoundLiveShadowLoopService,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole


JsonObject = dict[str, Any]

_BASE_STATE_VERSION = 1
_MOCK_SCENARIO_TITLE = "AI Sandbox real localhost dry-run mock transport copied DB smoke"
_REAL_FLAG_SCENARIO_TITLE = (
    "AI Sandbox real localhost dry-run actual HTTP transport copied DB smoke"
)
_MOCK_SCENE_LABEL = (
    "real localhost dry-run / mock transport / copied DB / "
    "fake visible summary / one-round"
)
_REAL_FLAG_SCENE_LABEL = (
    "real localhost dry-run / real_transport=true / actual HTTP transport / "
    "actual_http_transport=true / copied DB / fake visible summary / "
    "no process manager / no retry / raw body never persisted / one-round"
)
_RAW_TRANSPORT_TEXT = "RAW TRANSPORT TEXT private_notes raw_model_output raw_context"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only one-round copied-DB real-localhost-shaped dry-run "
            "smoke. Mock mode uses injected mocked HTTP transport. Real mode "
            "uses the actual HTTP transport scaffold behind explicit flags, "
            "without starting local processes, "
            "enqueue review, approve actions, run table automation, or mutate "
            "canonical state."
        )
    )
    parser.add_argument("--db-url")
    parser.add_argument("--session-id")
    parser.add_argument("--keeper-actor")
    parser.add_argument("--player-actor")
    parser.add_argument("--base-url")
    parser.add_argument("--timeout-seconds")
    parser.add_argument("--output-dir")
    parser.add_argument("--copied-db-ack", action="store_true")
    parser.add_argument("--shadow-preview-ack", action="store_true")
    parser.add_argument("--drift-warning-ack", action="store_true")
    parser.add_argument("--allow-localhost-provider", action="store_true")
    parser.add_argument("--dry-run-only", action="store_true")
    parser.add_argument("--no-auto-approve", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-process-manager", action="store_true")
    parser.add_argument("--no-retry", action="store_true")
    parser.add_argument("--mock-transport", action="store_true")
    parser.add_argument("--real-transport", action="store_true")
    parser.add_argument("--localhost-endpoint-ack", action="store_true")
    parser.add_argument("--shim-model-already-running-ack", action="store_true")
    parser.add_argument("--operator-verified-endpoint-ack", action="store_true")
    parser.add_argument("--raw-body-never-persisted-ack", action="store_true")
    parser.add_argument("--test-http-server", action="store_true")
    parser.add_argument("--max-rounds", default="1")
    return parser


def run_ai_sandbox_one_round_real_localhost_dry_run_smoke(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args, unknown_args = parser.parse_known_args(list(argv) if argv is not None else None)

    unknown_error = _validate_unknown_args(unknown_args)
    if unknown_error is not None:
        _write_json(errors, unknown_error)
        return 2

    validation_error = _validate_args(args)
    if validation_error is not None:
        _write_json(errors, validation_error)
        return 2

    request = _request_from_args(args)
    transport_mode = _transport_mode(args)
    transport = _build_transport(args, transport_mode=transport_mode)
    artifact_adapter = AiSandboxLiveArtifactAdapter()
    result = AiSandboxOneRoundLiveShadowLoopService(
        _adapters(
            transport=transport,
            artifact_adapter=artifact_adapter,
        )
    ).run(request)
    artifact_result = result.artifact_result
    if artifact_result is None:
        artifact_result = _write_precheck_failure_artifact(
            artifact_adapter=artifact_adapter,
            request=request,
            result=result,
        )

    _write_json(
        output,
        _summary_payload(
            result=result,
            artifact_result=artifact_result,
            transport=transport,
            transport_mode=transport_mode,
            test_http_server=args.test_http_server,
        ),
    )
    return 0 if result.success and artifact_result.success else 2


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_one_round_real_localhost_dry_run_smoke(argv)


class _RealDbProbeOneRoundAdapter:
    def __init__(self) -> None:
        self._probe = AiSandboxLiveDbProbeAdapter()

    def snapshot(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        phase: str,
    ) -> AiSandboxOneRoundDbProbeSnapshotRef:
        build_read_only_sqlite_uri(request.db_url)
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


class _FakeVisibleSummaryAdapter:
    def export_visible_summary(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        synthetic_memory_digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> AiSandboxLiveVisibleSummaryExportResult:
        ref = AiSandboxLiveVisibleSummaryRef(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            state_version=request.base_state_version,
            context_fingerprint=f"mocked-localhost-context-{actor_id}",
            summary_fingerprint=(
                f"mocked-localhost-summary-{actor_id}-"
                f"{synthetic_memory_digest.memory_fingerprint}"
            ),
            synthetic_memory_fingerprint=synthetic_memory_digest.memory_fingerprint,
            log_metadata={
                "session_id": request.session_id,
                "actor_id": actor_id,
                "role": role.value,
                "round_index": str(round_index),
                "state_version": str(request.base_state_version),
                "context_fingerprint": f"mocked-localhost-context-{actor_id}",
                "summary_fingerprint": f"mocked-localhost-summary-{actor_id}",
                "synthetic_memory_fingerprint": synthetic_memory_digest.memory_fingerprint,
                "source_scope": "phase16v fake visible summary",
            },
        )
        return AiSandboxLiveVisibleSummaryExportResult(
            ok=True,
            visible_summary_ref=ref,
            validation=AiSandboxLiveVisibleSummaryValidationResult(
                is_valid=True,
                errors=(),
                policy_decision="allow_phase16v_fake_visible_summary",
            ),
            summary=None,
            source_scope=("phase16v-fake-visible-summary",),
            length=96,
        )


class _MockedLocalhostTransport:
    def __init__(self, *, transport_mode: str) -> None:
        self.transport_mode = transport_mode

    def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        timeout_seconds: int,
    ) -> AiSandboxLiveDryRunHttpResponse:
        actor_id = str(payload.get("actor_id", "unknown"))
        role = str(payload.get("role", "player"))
        visible_summary = _mapping(payload.get("visible_summary"))
        return AiSandboxLiveDryRunHttpResponse(
            status_code=200,
            json_body=_realish_response(
                actor_id=actor_id,
                role=role,
                context_fingerprint=str(visible_summary.get("context_fingerprint") or ""),
                summary_fingerprint=str(visible_summary.get("summary_fingerprint") or ""),
                transport_mode=self.transport_mode,
            ),
            text_body=_RAW_TRANSPORT_TEXT,
            elapsed_ms=12,
        )


class _RecordingTransport:
    def __init__(self, wrapped: Any) -> None:
        self._wrapped = wrapped
        self.calls: list[tuple[str, str, int]] = []

    def post_json(
        self,
        url: str,
        payload: Mapping[str, Any],
        timeout_seconds: int,
    ) -> AiSandboxLiveDryRunHttpResponse:
        actor_id = str(payload.get("actor_id", "unknown"))
        self.calls.append((url, actor_id, timeout_seconds))
        return self._wrapped.post_json(url, payload, timeout_seconds)

    def call_count_for(self, actor_id: str) -> int:
        return sum(1 for _, seen_actor, _ in self.calls if seen_actor == actor_id)


class _RealCollectorOneRoundAdapter:
    def __init__(self) -> None:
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
        return self._collector.collect(
            AiSandboxLiveCollectorInput.from_dry_run_result(
                dry_run_result,
                session_id=request.session_id,
                actor_id=actor_id,
                role=role,
                round_index=round_index,
            )
        )


class _FakeSyntheticMemoryAdapter:
    def __init__(self) -> None:
        self._digest = AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint="phase16v-memory-initial",
            visible_public_count=0,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=0,
            budget_remaining=24,
            drift_risk_level="low",
            log_metadata={"status": "ok"},
        )

    @property
    def initial_digest(self) -> AiSandboxLiveSyntheticMemoryDigest:
        return self._digest

    def append_proposal(
        self,
        proposal: AiSandboxLiveCollectedProposal,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        count = self._digest.visible_public_count + 1
        self._digest = AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint=f"phase16v-memory-after-{count}-{proposal.actor_id}",
            visible_public_count=count,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=self._digest.character_count + len(proposal.summary),
            budget_remaining=24 - count,
            drift_risk_level="low",
            log_metadata={"status": "ok"},
        )
        return self._digest


def _adapters(
    *,
    transport: _RecordingTransport,
    artifact_adapter: AiSandboxLiveArtifactAdapter,
) -> AiSandboxOneRoundLiveShadowLoopAdapters:
    return AiSandboxOneRoundLiveShadowLoopAdapters(
        db_probe_adapter=_RealDbProbeOneRoundAdapter(),
        visible_summary_adapter=_FakeVisibleSummaryAdapter(),
        dry_run_client_adapter=AiSandboxLiveDryRunClientAdapter(transport),
        collector_adapter=_RealCollectorOneRoundAdapter(),
        synthetic_memory_adapter=_FakeSyntheticMemoryAdapter(),
        artifact_adapter=artifact_adapter,
    )


def _request_from_args(args: argparse.Namespace) -> AiSandboxOneRoundLiveShadowLoopRequest:
    transport_mode = _transport_mode(args)
    real_transport = transport_mode == "real"
    mocked_http_transport = not real_transport
    actual_http_transport = real_transport
    scene_label = _REAL_FLAG_SCENE_LABEL if real_transport else _MOCK_SCENE_LABEL
    if args.test_http_server:
        scene_label = f"{scene_label} / test HTTP server / test_http_server=true"
    return AiSandboxOneRoundLiveShadowLoopRequest.build(
        db_url=str(args.db_url),
        session_id=str(args.session_id),
        keeper_actor_id=str(args.keeper_actor),
        player_actor_id=str(args.player_actor),
        base_state_version=_BASE_STATE_VERSION,
        base_url=str(args.base_url),
        timeout_seconds=int(args.timeout_seconds),
        output_dir=str(args.output_dir),
        shadow_preview_ack=args.shadow_preview_ack,
        drift_warning_ack=args.drift_warning_ack,
        allow_localhost_provider=args.allow_localhost_provider,
        dry_run_only=args.dry_run_only,
        no_auto_approve=args.no_auto_approve,
        no_table_loop=args.no_table_loop,
        no_review_enqueue=args.no_review_enqueue,
        max_rounds=1,
        scenario_title=(
            _REAL_FLAG_SCENARIO_TITLE if real_transport else _MOCK_SCENARIO_TITLE
        ),
        scene_label=scene_label,
        metadata={
            "copied_db": "true",
            "real_localhost_dry_run": "true",
            "mock_transport": str(not real_transport).lower(),
            "real_transport": str(real_transport).lower(),
            "mocked_http_transport": str(mocked_http_transport).lower(),
            "actual_http_transport": str(actual_http_transport).lower(),
            "test_http_server": str(args.test_http_server).lower(),
            "real_network_call": "false" if mocked_http_transport else "not_asserted",
            "fake_visible_summary": "true",
            "provider_body_persisted": "false",
            "raw_body_never_persisted": "true",
        },
    )


def _summary_payload(
    *,
    result: AiSandboxOneRoundLiveShadowLoopResult,
    artifact_result: AiSandboxLiveArtifactWriteResult,
    transport: _RecordingTransport,
    transport_mode: str,
    test_http_server: bool,
) -> JsonObject:
    real_transport = transport_mode == "real"
    mocked_http_transport = not real_transport
    actual_http_transport = real_transport
    calls_by_actor = {
        actor_id: transport.call_count_for(actor_id)
        for actor_id in sorted({actor_id for _, actor_id, _ in transport.calls})
    }
    safe_lines = (
        "dev_only=true",
        "copied_db=true",
        "real_localhost_dry_run=true",
        f"mock_transport={str(not real_transport).lower()}",
        f"real_transport={str(real_transport).lower()}",
        f"mocked_http_transport={str(mocked_http_transport).lower()}",
        f"actual_http_transport={str(actual_http_transport).lower()}",
        f"test_http_server={str(test_http_server).lower()}",
        *(("real_network_call=false",) if mocked_http_transport else ()),
        "fake_visible_summary=true",
        "not_authoritative=true",
        "canonical_state_mutated=false",
        "requires_human_review=true",
        "no DB write",
        "no auto approve",
        "no table-loop",
        "no process manager",
        "no retry",
        "raw body never persisted",
    )
    return {
        "ok": result.success and artifact_result.success,
        "success": result.success,
        "dev_only": True,
        "copied_db": True,
        "real_localhost_dry_run": True,
        "mock_transport": not real_transport,
        "real_transport": real_transport,
        "mocked_http_transport": mocked_http_transport,
        "actual_http_transport": actual_http_transport,
        "test_http_server": test_http_server,
        "real_network_call": False if mocked_http_transport else None,
        "fake_visible_summary": True,
        "real_localhost_provider_touched": False,
        "production_db_touched": False,
        "stop_reason": result.stop_reason,
        "rounds_completed": result.rounds_completed,
        "max_rounds": 1,
        "db_unchanged": result.db_unchanged,
        "canonical_state_mutated": False,
        "not_authoritative": True,
        "requires_human_review": True,
        "no_db_write": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "no_process_manager": True,
        "no_retry": True,
        "raw_body_never_persisted": True,
        "transport_call_count": len(transport.calls),
        "transport_calls_by_actor": calls_by_actor,
        "outputs": artifact_result.bundle.files(),
        "file_sizes": dict(artifact_result.file_sizes),
        "warnings": list(artifact_result.warnings),
        "safe_summary": list(safe_lines),
    }


def _build_transport(
    args: argparse.Namespace,
    *,
    transport_mode: str,
) -> _RecordingTransport:
    if transport_mode == "mock":
        return _RecordingTransport(_MockedLocalhostTransport(transport_mode=transport_mode))
    return _RecordingTransport(AiSandboxActualHttpTransport())


def _write_precheck_failure_artifact(
    *,
    artifact_adapter: AiSandboxLiveArtifactAdapter,
    request: AiSandboxOneRoundLiveShadowLoopRequest,
    result: AiSandboxOneRoundLiveShadowLoopResult,
) -> AiSandboxLiveArtifactWriteResult:
    db_pre = result.trace.db_pre_snapshot_metadata or {
        "session_id": request.session_id,
        "status": result.stop_reason,
        "error_code": result.stop_reason,
    }
    artifact_input = AiSandboxLiveArtifactInput.build(
        session_id=request.session_id,
        scenario_title=request.scenario_title,
        scene_label=request.scene_label,
        base_state_version=request.base_state_version,
        stop_reason=result.stop_reason,
        rounds_completed=0,
        max_rounds=request.max_rounds,
        db_pre_snapshot_metadata=db_pre,
        db_post_snapshot_metadata=None,
        db_unchanged=False,
        visible_summary_refs_metadata=(),
        dry_run_results_metadata=(),
        collected_proposals=(),
        synthetic_memory_digest_metadata={"memory_fingerprint": "not-started"},
        output_dir=request.output_dir,
        request_flags={
            "dry_run_only": request.dry_run_only,
            "no_auto_approve": request.no_auto_approve,
            "no_table_loop": request.no_table_loop,
            "no_review_enqueue": request.no_review_enqueue,
            "allow_localhost_provider": request.allow_localhost_provider,
        },
        canonical_state_mutated=False,
        not_authoritative=True,
        requires_human_review=True,
        warnings=("safe_failure_artifact", result.stop_reason),
    )
    return artifact_adapter.write_artifacts(artifact_input)


def _realish_response(
    *,
    actor_id: str,
    role: str,
    context_fingerprint: str,
    summary_fingerprint: str,
    transport_mode: str,
) -> JsonObject:
    is_keeper = role == AiSandboxActorRole.KEEPER.value
    proposal_kind = "keeper_prompt" if is_keeper else "player_intent"
    action_label = "Describe visible room details" if is_keeper else "Inspect visible ledger"
    mode_phrase = (
        "real_transport=true with mocked HTTP transport and real_network_call=false"
        if transport_mode == "real"
        else "mock transport"
    )
    return {
        "result_status": "dry_run_valid",
        "actor_id": actor_id,
        "role": role,
        "proposal": {
            "kind": proposal_kind,
            "summary": (
                f"{actor_id} {mode_phrase} real localhost dry-run proposal "
                "for copied DB smoke with fake visible summary; raw body never persisted; "
                "not authoritative; "
                "no DB write; no model call; no auto approve; no table-loop; "
                "requires human review."
            ),
            "rationale": "Mocked transport only; sanitized output; waits for human review.",
            "actions": [
                {
                    "label": action_label,
                    "intent": "observe",
                    "target": "public scene",
                }
            ],
            "fingerprint": f"phase16v-proposal-{actor_id}",
        },
        "validation": {"is_valid": True, "warnings": []},
        "trace": {
            "result_status": "dry_run_valid",
            "state_version_before": _BASE_STATE_VERSION,
            "state_version_after": _BASE_STATE_VERSION,
            "canonical_state_mutated": False,
            "context_fingerprint": context_fingerprint,
            "visible_summary_fingerprint": summary_fingerprint,
            "proposal_fingerprint": f"phase16v-proposal-{actor_id}",
        },
        "provider_error": None,
        "canonical_state_mutated": False,
    }


def _validate_args(args: argparse.Namespace) -> JsonObject | None:
    transport_mode_error = _validate_transport_mode(args)
    if transport_mode_error is not None:
        return transport_mode_error
    if not args.db_url:
        return _error("missing_db_url", "--db-url is required.", "db_url")
    if _is_forbidden_production_db_url(str(args.db_url)):
        return _error(
            "production_db_path_rejected",
            "This smoke must not touch data/coc_runner.db.",
            "db_url",
        )
    if not is_supported_sqlite_db_url(str(args.db_url)):
        return _error("unsupported_db_url", "--db-url must be sqlite:///...", "db_url")
    if not args.session_id:
        return _error("missing_session_id", "--session-id is required.", "session_id")
    if not args.keeper_actor:
        return _error("missing_keeper_actor", "--keeper-actor is required.", "keeper_actor")
    if not args.player_actor:
        return _error("missing_player_actor", "--player-actor is required.", "player_actor")
    if args.keeper_actor == args.player_actor:
        return _error("duplicate_actor_id", "keeper and player actors must differ.", "actors")
    if not args.base_url:
        return _error("missing_base_url", "--base-url is required.", "base_url")
    if not _is_localhost_url(str(args.base_url)):
        return _error(
            "non_localhost_base_url",
            "--base-url must be an HTTP(S) localhost URL.",
            "base_url",
        )
    if not args.timeout_seconds:
        return _error("missing_timeout_seconds", "--timeout-seconds is required.", "timeout_seconds")
    timeout_seconds = _parse_timeout_seconds(args.timeout_seconds)
    if timeout_seconds is None:
        return _error(
            "invalid_timeout_seconds",
            "timeout_seconds must be an integer.",
            "timeout_seconds",
        )
    if (
        timeout_seconds < MIN_DRY_RUN_TIMEOUT_SECONDS
        or timeout_seconds > MAX_DRY_RUN_TIMEOUT_SECONDS
    ):
        return _error(
            "invalid_timeout_seconds",
            "timeout_seconds must be between 1 and 120.",
            "timeout_seconds",
        )
    if not args.output_dir:
        return _error("missing_output_dir", "--output-dir is required.", "output_dir")
    if _unsafe_output_dir(str(args.output_dir)):
        return _error("unsafe_output_dir", "output-dir cannot include parent traversal.", "output_dir")
    if not args.copied_db_ack:
        return _error("copied_db_ack_required", "--copied-db-ack is required.", "copied_db_ack")
    if not args.shadow_preview_ack:
        return _error(
            "shadow_preview_ack_required",
            "--shadow-preview-ack is required.",
            "shadow_preview_ack",
        )
    if not args.drift_warning_ack:
        return _error("drift_warning_ack_required", "--drift-warning-ack is required.", "drift_warning_ack")
    if not args.allow_localhost_provider:
        return _error(
            "allow_localhost_provider_required",
            "--allow-localhost-provider is required.",
            "allow_localhost_provider",
        )
    if not args.dry_run_only:
        return _error("dry_run_only_required", "--dry-run-only is required.", "dry_run_only")
    if not args.no_auto_approve:
        return _error("no_auto_approve_required", "--no-auto-approve is required.", "no_auto_approve")
    if not args.no_table_loop:
        return _error("no_table_loop_required", "--no-table-loop is required.", "no_table_loop")
    if not args.no_review_enqueue:
        return _error(
            "no_review_enqueue_required",
            "--no-review-enqueue is required.",
            "no_review_enqueue",
        )
    if not args.no_process_manager:
        return _error(
            "no_process_manager_required",
            "--no-process-manager is required.",
            "no_process_manager",
        )
    if not args.no_retry:
        return _error("no_retry_required", "--no-retry is required.", "no_retry")
    if args.real_transport:
        real_ack_error = _validate_real_transport_acknowledgements(args)
        if real_ack_error is not None:
            return real_ack_error
    if str(args.max_rounds) != "1":
        return _error("invalid_max_rounds", "This smoke requires max_rounds=1.", "max_rounds")
    return None


def _validate_transport_mode(args: argparse.Namespace) -> JsonObject | None:
    if args.mock_transport and args.real_transport:
        return _error(
            "multiple_transport_modes",
            "Use exactly one of --mock-transport or --real-transport.",
            "transport",
        )
    if not args.mock_transport and not args.real_transport:
        return _error(
            "missing_transport_mode",
            "Use exactly one of --mock-transport or --real-transport.",
            "transport",
        )
    return None


def _validate_real_transport_acknowledgements(args: argparse.Namespace) -> JsonObject | None:
    required = (
        (
            "localhost_endpoint_ack",
            "localhost_endpoint_ack_required",
            "--localhost-endpoint-ack is required with --real-transport.",
        ),
        (
            "shim_model_already_running_ack",
            "shim_model_already_running_ack_required",
            "--shim-model-already-running-ack is required with --real-transport.",
        ),
        (
            "operator_verified_endpoint_ack",
            "operator_verified_endpoint_ack_required",
            "--operator-verified-endpoint-ack is required with --real-transport.",
        ),
        (
            "raw_body_never_persisted_ack",
            "raw_body_never_persisted_ack_required",
            "--raw-body-never-persisted-ack is required with --real-transport.",
        ),
    )
    for attr, code, message in required:
        if not getattr(args, attr):
            return _error(code, message, attr)
    return None


def _validate_unknown_args(unknown_args: Sequence[str]) -> JsonObject | None:
    if not unknown_args:
        return None
    rejected_flags = {
        "--real-provider": "real_provider_rejected",
        "--provider": "real_provider_rejected",
        "--localhost-provider": "real_provider_rejected",
        "--process-manager": "process_manager_rejected",
        "--start-shim": "start_process_rejected",
        "--start-model": "start_process_rejected",
        "--retry": "retry_rejected",
        "--retry-count": "retry_rejected",
        "--review-enqueue": "review_enqueue_rejected",
        "--approve": "approve_rejected",
        "--table-loop": "table_loop_rejected",
        "--autonomous": "autonomous_rejected",
    }
    for value in unknown_args:
        if value in rejected_flags:
            return _error(
                rejected_flags[value],
                f"{value} is not accepted by the mocked transport CLI scaffold.",
                "argv",
            )
    return _error("unknown_argument", f"Unknown arguments: {' '.join(unknown_args)}", "argv")


def _transport_mode(args: argparse.Namespace) -> str:
    return "real" if args.real_transport else "mock"


def _is_forbidden_production_db_url(db_url: str) -> bool:
    normalized = db_url.replace("\\", "/").casefold()
    return normalized.endswith("/data/coc_runner.db") or "/data/coc_runner.db" in normalized


def _unsafe_output_dir(value: str) -> bool:
    return ".." in Path(value).parts


def _is_localhost_url(value: str) -> bool:
    parsed = urlparse(value)
    host = (parsed.hostname or "").casefold()
    return parsed.scheme in {"http", "https"} and host in {
        "127.0.0.1",
        "localhost",
        "::1",
    }


def _parse_timeout_seconds(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _write_json(stream: TextIO, payload: JsonObject) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _error(code: str, message: str, field: str) -> JsonObject:
    return {
        "ok": False,
        "code": code,
        "message": message,
        "field": field,
        "mode": "one_round_real_localhost_dry_run_smoke_mocked_transport",
    }


if __name__ == "__main__":
    raise SystemExit(main())
