from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_live_artifact_adapter import (
    AiSandboxLiveArtifactAdapter,
    AiSandboxLiveArtifactInput,
    AiSandboxLiveArtifactWriteResult,
)
from coc_runner.application.ai_sandbox_live_collector_adapter import (
    AiSandboxLiveCollectorResult,
    AiSandboxLiveCollectorValidationResult,
)
from coc_runner.application.ai_sandbox_live_db_probe_adapter import (
    AiSandboxLiveDbProbeAdapter,
    AiSandboxLiveDbProbeTarget,
    build_read_only_sqlite_uri,
    is_supported_sqlite_db_url,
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

_BASE_STATE_VERSION = 7
_INTERNAL_FAKE_BASE_URL = "http://127.0.0.1:1/fake-dry-run"
_SCENARIO_TITLE = "AI Sandbox real DB probe + fake dry-run one-round smoke"
_SCENE_LABEL = "real DB probe / fake dry-run / one-round"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only one-round smoke using a real read-only DB probe "
            "and fake visible-summary/dry-run/collector/synthetic-memory adapters. "
            "This command does not call providers, start shim/model processes, "
            "enqueue review, approve actions, or run table automation."
        )
    )
    parser.add_argument("--db-url")
    parser.add_argument("--session-id")
    parser.add_argument("--keeper-actor")
    parser.add_argument("--player-actor")
    parser.add_argument("--output-dir")
    parser.add_argument("--use-real-db-probe", action="store_true")
    parser.add_argument("--fake-visible-summary", action="store_true")
    parser.add_argument("--fake-dry-run", action="store_true")
    parser.add_argument("--shadow-preview-ack", action="store_true")
    parser.add_argument("--drift-warning-ack", action="store_true")
    parser.add_argument("--dry-run-only", action="store_true")
    parser.add_argument("--no-auto-approve", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--max-rounds", default="1")
    parser.add_argument("--simulate-db-post-mutation", action="store_true", help=argparse.SUPPRESS)
    return parser


def run_ai_sandbox_one_round_real_db_fake_dry_run_smoke(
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
    artifact_adapter = AiSandboxLiveArtifactAdapter()
    result = AiSandboxOneRoundLiveShadowLoopService(
        _adapters(
            artifact_adapter=artifact_adapter,
            simulate_db_post_mutation=args.simulate_db_post_mutation,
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
            args=args,
            result=result,
            artifact_result=artifact_result,
        ),
    )
    return 0 if result.success and artifact_result.success else 2


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_one_round_real_db_fake_dry_run_smoke(argv)


class _RealDbProbeOneRoundAdapter:
    def __init__(
        self,
        *,
        simulate_db_post_mutation: bool = False,
    ) -> None:
        self._probe = AiSandboxLiveDbProbeAdapter()
        self._simulate_db_post_mutation = simulate_db_post_mutation

    def snapshot(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        phase: str,
    ) -> AiSandboxOneRoundDbProbeSnapshotRef:
        build_read_only_sqlite_uri(request.db_url)
        if phase == "post" and self._simulate_db_post_mutation:
            _mutate_explicit_test_db(request.db_url, request.session_id)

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
            context_fingerprint=f"fake-visible-context-{actor_id}-{request.base_state_version}",
            summary_fingerprint=f"fake-visible-summary-{actor_id}-{synthetic_memory_digest.memory_fingerprint}",
            synthetic_memory_fingerprint=synthetic_memory_digest.memory_fingerprint,
            log_metadata={
                "session_id": request.session_id,
                "actor_id": actor_id,
                "role": role.value,
                "round_index": str(round_index),
                "source_scope": "phase16n fake visible summary",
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
            source_scope=("phase16n-fake-visible-summary",),
            length=72,
        )


class _FakeDryRunClientAdapter:
    def run_dry_run(self, request: Any) -> AiSandboxLiveDryRunClientResult:
        proposal_fingerprint = f"fake-dry-run-proposal-{request.actor_id}"
        return AiSandboxLiveDryRunClientResult(
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            sanitized_result={
                "result_status": "dry_run_valid",
                "mode": "real DB probe + fake dry-run one-round smoke",
                "proposal": {
                    "kind": "observe",
                    "summary": (
                        f"{request.actor_id} fake dry-run proposal; real DB probe; "
                        "not authoritative; no DB write; no model call; "
                        "no auto approve; no table-loop; requires human review."
                    ),
                    "rationale": "Deterministic fake dry-run; no provider call.",
                    "fingerprint": proposal_fingerprint,
                },
                "trace": {
                    "state_version_before": request.visible_summary_ref.state_version,
                    "state_version_after": request.visible_summary_ref.state_version,
                    "canonical_state_mutated": False,
                },
            },
            validation=AiSandboxLiveDryRunClientValidationResult(
                is_valid=True,
                errors=(),
                policy_decision="allow_fake_dry_run",
            ),
            elapsed_ms=1,
            proposal_fingerprint=proposal_fingerprint,
            state_version=request.visible_summary_ref.state_version,
            context_fingerprint=request.visible_summary_ref.context_fingerprint,
            summary_fingerprint=request.visible_summary_ref.summary_fingerprint,
            synthetic_memory_fingerprint=request.visible_summary_ref.synthetic_memory_fingerprint,
            log_metadata={"transport": "fake", "fake_dry_run": True, "no_retry": True},
        )


class _FakeCollectorAdapter:
    def collect(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        dry_run_result: AiSandboxLiveDryRunClientResult,
    ) -> AiSandboxLiveCollectorResult:
        proposal = _mapping(dry_run_result.sanitized_result.get("proposal"))
        collected = AiSandboxLiveCollectedProposal(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            summary=str(proposal.get("summary") or "fake dry-run proposal"),
            action_label=f"phase16n_fake_{role.value}_observe",
            rationale_summary=str(proposal.get("rationale") or "fake collector rationale"),
            proposal_fingerprint=str(
                proposal.get("fingerprint")
                or dry_run_result.proposal_fingerprint
                or f"fake-dry-run-proposal-{actor_id}"
            ),
            validation_status="valid",
            warnings=("fake_dry_run", "real_db_probe"),
        )
        return AiSandboxLiveCollectorResult(
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            validation=AiSandboxLiveCollectorValidationResult(
                is_valid=True,
                errors=(),
                policy_decision="allow_fake_collector",
            ),
            collected_proposal=collected,
            elapsed_ms=dry_run_result.elapsed_ms,
            proposal_fingerprint=collected.proposal_fingerprint,
            state_version=dry_run_result.state_version,
            context_fingerprint=dry_run_result.context_fingerprint,
            summary_fingerprint=dry_run_result.summary_fingerprint,
            synthetic_memory_fingerprint=dry_run_result.synthetic_memory_fingerprint,
            canonical_state_mutated=False,
            not_authoritative=True,
            requires_human_review=True,
            log_metadata={
                "actor_id": actor_id,
                "role": role.value,
                "proposal_kind": "fake_dry_run_proposal",
                "validation_status": "valid",
            },
        )


class _FakeSyntheticMemoryAdapter:
    def __init__(self) -> None:
        self._digest = AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint="phase16n-memory-initial",
            visible_public_count=0,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=0,
            budget_remaining=24,
            drift_risk_level="low",
            log_metadata={"mode": "fake-synthetic-memory"},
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
            memory_fingerprint=f"phase16n-memory-after-{count}-{proposal.actor_id}",
            visible_public_count=count,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=self._digest.character_count + len(proposal.summary),
            budget_remaining=24 - count,
            drift_risk_level="low",
            log_metadata={"mode": "fake-synthetic-memory-append"},
        )
        return self._digest


def _adapters(
    *,
    artifact_adapter: AiSandboxLiveArtifactAdapter,
    simulate_db_post_mutation: bool,
) -> AiSandboxOneRoundLiveShadowLoopAdapters:
    return AiSandboxOneRoundLiveShadowLoopAdapters(
        db_probe_adapter=_RealDbProbeOneRoundAdapter(
            simulate_db_post_mutation=simulate_db_post_mutation,
        ),
        visible_summary_adapter=_FakeVisibleSummaryAdapter(),
        dry_run_client_adapter=_FakeDryRunClientAdapter(),
        collector_adapter=_FakeCollectorAdapter(),
        synthetic_memory_adapter=_FakeSyntheticMemoryAdapter(),
        artifact_adapter=artifact_adapter,
    )


def _request_from_args(args: argparse.Namespace) -> AiSandboxOneRoundLiveShadowLoopRequest:
    return AiSandboxOneRoundLiveShadowLoopRequest.build(
        db_url=args.db_url,
        session_id=args.session_id,
        keeper_actor_id=args.keeper_actor,
        player_actor_id=args.player_actor,
        base_state_version=_BASE_STATE_VERSION,
        base_url=_INTERNAL_FAKE_BASE_URL,
        timeout_seconds=30,
        output_dir=str(args.output_dir),
        shadow_preview_ack=args.shadow_preview_ack,
        drift_warning_ack=args.drift_warning_ack,
        allow_localhost_provider=True,
        dry_run_only=args.dry_run_only,
        no_auto_approve=args.no_auto_approve,
        no_table_loop=args.no_table_loop,
        no_review_enqueue=args.no_review_enqueue,
        max_rounds=1,
        scenario_title=_SCENARIO_TITLE,
        scene_label=_SCENE_LABEL,
        metadata={
            "real_db_probe": "true",
            "fake_visible_summary": "true",
            "fake_dry_run": "true",
            "no_real_provider": "true",
        },
    )


def _summary_payload(
    *,
    args: argparse.Namespace,
    result: AiSandboxOneRoundLiveShadowLoopResult,
    artifact_result: AiSandboxLiveArtifactWriteResult,
) -> JsonObject:
    return {
        "ok": result.success and artifact_result.success,
        "success": result.success,
        "stop_reason": result.stop_reason,
        "rounds_completed": result.rounds_completed,
        "max_rounds": 1,
        "db_unchanged": result.db_unchanged,
        "db_url": "explicit sqlite db_url",
        "real_db_probe": True,
        "fake_visible_summary": True,
        "fake_dry_run": True,
        "real_localhost_provider_touched": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "not_authoritative": True,
        "requires_human_review": True,
        "outputs": artifact_result.bundle.files(),
        "file_sizes": dict(artifact_result.file_sizes),
        "warnings": list(artifact_result.warnings),
    }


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


def _validate_args(args: argparse.Namespace) -> JsonObject | None:
    if not args.db_url:
        return _error("missing_db_url", "--db-url is required.", "db_url")
    if _is_forbidden_production_db_url(args.db_url):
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
    if not args.output_dir:
        return _error("missing_output_dir", "--output-dir is required.", "output_dir")
    if _unsafe_output_dir(str(args.output_dir)):
        return _error("unsafe_output_dir", "output-dir cannot include parent traversal.", "output_dir")
    if not args.use_real_db_probe:
        return _error("use_real_db_probe_required", "--use-real-db-probe is required.", "use_real_db_probe")
    if not args.fake_visible_summary:
        return _error(
            "fake_visible_summary_required",
            "--fake-visible-summary is required.",
            "fake_visible_summary",
        )
    if not args.fake_dry_run:
        return _error("fake_dry_run_required", "--fake-dry-run is required.", "fake_dry_run")
    if not args.shadow_preview_ack:
        return _error(
            "shadow_preview_ack_required",
            "--shadow-preview-ack is required.",
            "shadow_preview_ack",
        )
    if not args.drift_warning_ack:
        return _error("drift_warning_ack_required", "--drift-warning-ack is required.", "drift_warning_ack")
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
    if str(args.max_rounds) != "1":
        return _error("invalid_max_rounds", "This smoke requires max_rounds=1.", "max_rounds")
    return None


def _validate_unknown_args(unknown_args: Sequence[str]) -> JsonObject | None:
    if not unknown_args:
        return None
    provider_flags = {
        "--base-url",
        "--allow-localhost-provider",
        "--real-provider",
        "--provider",
        "--localhost-provider",
    }
    for value in unknown_args:
        if value in provider_flags:
            return _error(
                "real_provider_flag_rejected",
                "Provider/base-url flags are not accepted while dry-run is fake.",
                "provider_flags",
            )
    return _error("unknown_argument", f"Unknown arguments: {' '.join(unknown_args)}", "argv")


def _mutate_explicit_test_db(db_url: str, session_id: str) -> None:
    path = Path(str(db_url).removeprefix("sqlite:///"))
    with sqlite3.connect(path) as connection:
        row = connection.execute(
            "SELECT session_json FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return
        payload = json.loads(str(row[0]))
        payload["draft_actions"] = [{"id": "phase16n-test-mutation"}]
        connection.execute(
            "UPDATE sessions SET session_json = ? WHERE session_id = ?",
            (json.dumps(payload, ensure_ascii=False, sort_keys=True), session_id),
        )


def _is_forbidden_production_db_url(db_url: str) -> bool:
    normalized = db_url.replace("\\", "/").casefold()
    return normalized.endswith("/data/coc_runner.db") or "/data/coc_runner.db" in normalized


def _unsafe_output_dir(value: str) -> bool:
    return ".." in Path(value).parts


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
        "mode": "one_round_real_db_fake_dry_run_smoke",
    }


if __name__ == "__main__":
    raise SystemExit(main())
