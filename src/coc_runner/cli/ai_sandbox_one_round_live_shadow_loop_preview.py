from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_live_artifact_adapter import (
    AiSandboxLiveArtifactAdapter,
)
from coc_runner.application.ai_sandbox_live_collector_adapter import (
    AiSandboxLiveCollectorResult,
    AiSandboxLiveCollectorValidationResult,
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

_SAMPLE_NAME = "fog-hotel-one-round-fake"
_SCENARIO_TITLE = "雾港旅店的低语 one-round fake-adapter"
_SCENE_LABEL = "旅店账房 live shadow loop"
_BASE_STATE_VERSION = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only one-round fake live shadow loop artifact preview. "
            "This command uses built-in fake adapters only; it does not open DBs, "
            "call localhost providers, start shim/model processes, enqueue review, "
            "approve actions, or run table automation."
        )
    )
    parser.add_argument("--sample")
    parser.add_argument("--db-url")
    parser.add_argument("--session-id")
    parser.add_argument("--keeper-actor")
    parser.add_argument("--player-actor")
    parser.add_argument("--base-url")
    parser.add_argument("--timeout-seconds", type=int, default=30)
    parser.add_argument("--output-dir")
    parser.add_argument("--shadow-preview-ack", action="store_true")
    parser.add_argument("--drift-warning-ack", action="store_true")
    parser.add_argument("--allow-localhost-provider", action="store_true")
    parser.add_argument("--dry-run-only", action="store_true")
    parser.add_argument("--no-auto-approve", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    return parser


def run_ai_sandbox_one_round_live_shadow_loop_preview(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    validation_error = _validate_args(args)
    if validation_error is not None:
        _write_json(errors, validation_error)
        return 2

    request = _request_from_args(args)
    service_result = AiSandboxOneRoundLiveShadowLoopService(
        _fake_adapters()
    ).run(request)
    if service_result.artifact_result is None or not service_result.artifact_result.success:
        _write_json(
            errors,
            {
                "ok": False,
                "code": "one_round_live_shadow_loop_artifact_failed",
                "stop_reason": service_result.stop_reason,
                "canonical_state_mutated": False,
                "not_authoritative": True,
                "requires_human_review": True,
            },
        )
        return 2

    _write_json(output, _summary_payload(args=args, result=service_result))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_one_round_live_shadow_loop_preview(argv)


class _FakeDbProbeAdapter:
    def snapshot(
        self,
        *,
        request: AiSandboxOneRoundLiveShadowLoopRequest,
        phase: str,
    ) -> AiSandboxOneRoundDbProbeSnapshotRef:
        return AiSandboxOneRoundDbProbeSnapshotRef(
            session_id=request.session_id,
            state_version=request.base_state_version,
            draft_count=0,
            reviewed_count=0,
            authoritative_count=4,
            fingerprint=f"fake-one-round-db-{request.session_id}",
            metadata={"status": "fake_read_only_probe", "phase": phase},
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
            context_fingerprint=f"fake-one-round-context-{actor_id}-{request.base_state_version}",
            summary_fingerprint=(
                f"fake-one-round-summary-{actor_id}-"
                f"{synthetic_memory_digest.memory_fingerprint}"
            ),
            synthetic_memory_fingerprint=synthetic_memory_digest.memory_fingerprint,
            log_metadata={
                "session_id": request.session_id,
                "actor_id": actor_id,
                "role": role.value,
                "round_index": str(round_index),
                "source_scope": "one-round fake-adapter visible summary",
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
            source_scope=("one-round-fake-adapter",),
            length=64,
        )


class _FakeDryRunClientAdapter:
    def run_dry_run(self, request: Any) -> AiSandboxLiveDryRunClientResult:
        role_label = "Keeper" if request.role == AiSandboxActorRole.KEEPER else "Player"
        proposal_fingerprint = f"fake-one-round-proposal-{request.actor_id}"
        return AiSandboxLiveDryRunClientResult(
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            sanitized_result={
                "result_status": "dry_run_valid",
                "mode": "one-round fake-adapter live shadow loop",
                "proposal": {
                    "kind": "observe",
                    "summary": (
                        f"{role_label} {request.actor_id} one-round fake-adapter "
                        "live shadow loop proposal; synthetic memory only; "
                        "not authoritative; no DB write; no model call; "
                        "no auto approve; no table-loop; requires human review."
                    ),
                    "rationale": "Deterministic fake dry-run client result.",
                    "fingerprint": proposal_fingerprint,
                },
                "trace": {
                    "state_version_before": request.visible_summary_ref.state_version,
                    "state_version_after": request.visible_summary_ref.state_version,
                    "canonical_state_mutated": False,
                    "context_fingerprint": request.visible_summary_ref.context_fingerprint,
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
            log_metadata={"transport": "fake", "no_retry": True},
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
            summary=str(proposal.get("summary") or "one-round fake-adapter proposal"),
            action_label=f"one_round_fake_{role.value}_observe",
            rationale_summary=str(proposal.get("rationale") or "fake collector rationale"),
            proposal_fingerprint=str(
                proposal.get("fingerprint")
                or dry_run_result.proposal_fingerprint
                or f"fake-one-round-proposal-{actor_id}"
            ),
            validation_status="valid",
            warnings=("fake_adapter_only",),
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
                "proposal_kind": "one_round_fake_proposal",
                "validation_status": "valid",
            },
        )


class _FakeSyntheticMemoryAdapter:
    def __init__(self) -> None:
        self._digest = AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint="fake-one-round-memory-initial",
            visible_public_count=0,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=0,
            budget_remaining=24,
            drift_risk_level="low",
            log_metadata={"mode": "one-round fake-adapter"},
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
            memory_fingerprint=f"fake-one-round-memory-after-{count}-{proposal.actor_id}",
            visible_public_count=count,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=self._digest.character_count + len(proposal.summary),
            budget_remaining=24 - count,
            drift_risk_level="low",
            log_metadata={"mode": "one-round fake-adapter append"},
        )
        return self._digest


def _fake_adapters() -> AiSandboxOneRoundLiveShadowLoopAdapters:
    return AiSandboxOneRoundLiveShadowLoopAdapters(
        db_probe_adapter=_FakeDbProbeAdapter(),
        visible_summary_adapter=_FakeVisibleSummaryAdapter(),
        dry_run_client_adapter=_FakeDryRunClientAdapter(),
        collector_adapter=_FakeCollectorAdapter(),
        synthetic_memory_adapter=_FakeSyntheticMemoryAdapter(),
        artifact_adapter=AiSandboxLiveArtifactAdapter(),
    )


def _request_from_args(args: argparse.Namespace) -> AiSandboxOneRoundLiveShadowLoopRequest:
    return AiSandboxOneRoundLiveShadowLoopRequest.build(
        db_url=args.db_url,
        session_id=args.session_id,
        keeper_actor_id=args.keeper_actor,
        player_actor_id=args.player_actor,
        base_state_version=_BASE_STATE_VERSION,
        base_url=args.base_url,
        timeout_seconds=args.timeout_seconds,
        output_dir=str(args.output_dir),
        shadow_preview_ack=args.shadow_preview_ack,
        drift_warning_ack=args.drift_warning_ack,
        allow_localhost_provider=args.allow_localhost_provider,
        dry_run_only=args.dry_run_only,
        no_auto_approve=args.no_auto_approve,
        no_table_loop=args.no_table_loop,
        no_review_enqueue=args.no_review_enqueue,
        max_rounds=1,
        scenario_title=_SCENARIO_TITLE,
        scene_label=_SCENE_LABEL,
        metadata={
            "sample": _SAMPLE_NAME,
            "mode": "one-round fake-adapter live shadow loop",
            "localhost_boundary": "localhost base_url only",
        },
    )


def _summary_payload(
    *,
    args: argparse.Namespace,
    result: AiSandboxOneRoundLiveShadowLoopResult,
) -> JsonObject:
    artifact_payload = (
        result.artifact_result.to_payload() if result.artifact_result is not None else {}
    )
    return {
        "ok": True,
        "success": result.success,
        "sample": args.sample,
        "mode": "one-round fake-adapter live shadow loop",
        "stop_reason": result.stop_reason,
        "rounds_completed": result.rounds_completed,
        "max_rounds": 1,
        "db_unchanged": result.db_unchanged,
        "canonical_state_mutated": False,
        "not_authoritative": True,
        "requires_human_review": True,
        "real_localhost_provider_touched": False,
        "production_db_touched": False,
        "outputs": artifact_payload.get("files", {}),
        "file_sizes": artifact_payload.get("file_sizes", {}),
    }


def _validate_args(args: argparse.Namespace) -> JsonObject | None:
    if not args.sample:
        return _error("missing_sample", "--sample is required.", "sample")
    if args.sample != _SAMPLE_NAME:
        return _error("unknown_sample", f"Unknown sample: {args.sample}", "sample")
    if not args.db_url:
        return _error("missing_db_url", "--db-url is required.", "db_url")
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
    if not _is_localhost_url(args.base_url):
        return _error("non_localhost_base_url", "base-url must be localhost.", "base_url")
    if args.timeout_seconds < 1 or args.timeout_seconds > 120:
        return _error(
            "invalid_timeout_seconds",
            "timeout-seconds must be between 1 and 120.",
            "timeout_seconds",
        )
    if not args.output_dir:
        return _error("missing_output_dir", "--output-dir is required.", "output_dir")
    if _unsafe_output_dir(args.output_dir):
        return _error(
            "unsafe_output_dir",
            "output-dir must not contain parent traversal.",
            "output_dir",
        )
    if not args.shadow_preview_ack:
        return _error(
            "shadow_preview_ack_required",
            "One-round fake live shadow preview requires --shadow-preview-ack.",
            "shadow_preview_ack",
        )
    if not args.drift_warning_ack:
        return _error(
            "drift_warning_ack_required",
            "One-round fake live shadow preview requires --drift-warning-ack.",
            "drift_warning_ack",
        )
    if not args.allow_localhost_provider:
        return _error(
            "allow_localhost_provider_required",
            "One-round fake live shadow preview requires --allow-localhost-provider.",
            "allow_localhost_provider",
        )
    if not args.dry_run_only:
        return _error("dry_run_only_required", "--dry-run-only is required.", "dry_run_only")
    if not args.no_auto_approve:
        return _error(
            "no_auto_approve_required",
            "--no-auto-approve is required.",
            "no_auto_approve",
        )
    if not args.no_table_loop:
        return _error("no_table_loop_required", "--no-table-loop is required.", "no_table_loop")
    if not args.no_review_enqueue:
        return _error(
            "no_review_enqueue_required",
            "--no-review-enqueue is required.",
            "no_review_enqueue",
        )
    return None


def _is_localhost_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and (parsed.hostname or "").lower() in {
        "127.0.0.1",
        "localhost",
        "::1",
    }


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
        "mode": "one_round_fake_live_shadow_loop_preview",
    }


if __name__ == "__main__":
    raise SystemExit(main())
