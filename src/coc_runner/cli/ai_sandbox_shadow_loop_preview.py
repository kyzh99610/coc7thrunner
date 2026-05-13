from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_loop_artifacts import (
    AiSandboxShadowLoopArtifactRenderer,
)
from coc_runner.application.ai_sandbox_shadow_loop_contract import (
    AiSandboxShadowCollectedProposal,
    AiSandboxShadowContextReference,
    AiSandboxShadowDryRunPortResult,
    AiSandboxShadowLoopArtifactManifest,
    AiSandboxShadowLoopDbProbeSnapshot,
    AiSandboxShadowLoopPortSet,
    AiSandboxShadowLoopRequest,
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


JsonObject = dict[str, Any]

_SAMPLE_NAME = "fog-hotel-loop"
_SCENARIO_TITLE = "雾港旅店的低语"
_SCENE_LABEL = "旅店账房"
_BASE_STATE_VERSION = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only fake-port AI sandbox shadow loop artifact preview. "
            "This command does not read DB state, call models, contact providers, "
            "approve, or run table automation."
        )
    )
    parser.add_argument("--sample", required=True)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--shadow-preview-ack", action="store_true")
    parser.add_argument("--drift-warning-ack", action="store_true")
    return parser


def run_ai_sandbox_shadow_loop_preview(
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

    output_dir = Path(args.output_dir)
    request = _request_from_args(args)
    ports = _fake_ports_for(output_dir=output_dir)
    service_result = AiSandboxShadowLoopService().run(request=request, ports=ports)
    artifact_result = AiSandboxShadowLoopArtifactRenderer().write_service_result(
        service_result=service_result,
        output_dir=output_dir,
        title="AI Sandbox Shadow Loop Preview",
    )
    if not artifact_result.success:
        _write_json(
            errors,
            {
                "ok": False,
                "code": "shadow_loop_artifact_write_failed",
                "warnings": list(artifact_result.warnings),
                "output_dir": str(output_dir),
            },
        )
        return 2

    _write_json(
        output,
        {
            "ok": True,
            "success": True,
            "sample": args.sample,
            "rounds": args.rounds,
            "players": args.players,
            "stop_reason": service_result.run_result.stop_reason.value,
            "canonical_state_mutated": False,
            "not_authoritative": True,
            "requires_human_review": True,
            "db_unchanged": service_result.run_result.db_unchanged,
            "outputs": artifact_result.to_payload()["files"],
            "file_sizes": dict(artifact_result.file_sizes),
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_shadow_loop_preview(argv)


def _validate_args(args: argparse.Namespace) -> JsonObject | None:
    if args.sample != _SAMPLE_NAME:
        return _error("unknown_sample", f"Unknown sample: {args.sample}", "sample")
    if args.rounds < 1 or args.rounds > 3:
        return _error("invalid_rounds", "rounds must be between 1 and 3.", "rounds")
    if args.players < 1 or args.players > 4:
        return _error("invalid_players", "players must be between 1 and 4.", "players")
    if not args.shadow_preview_ack:
        return _error(
            "shadow_preview_ack_required",
            "Fake shadow loop preview requires --shadow-preview-ack.",
            "shadow_preview_ack",
        )
    if not args.drift_warning_ack:
        return _error(
            "drift_warning_ack_required",
            "Fake shadow loop preview requires --drift-warning-ack.",
            "drift_warning_ack",
        )
    if _unsafe_output_dir(args.output_dir):
        return _error(
            "unsafe_output_dir",
            "output-dir must not contain parent traversal.",
            "output_dir",
        )
    return None


def _request_from_args(args: argparse.Namespace) -> AiSandboxShadowLoopRequest:
    player_ids = tuple(f"ai-investigator-{index}" for index in range(1, args.players + 1))
    return AiSandboxShadowLoopRequest.build(
        session_id="fake-shadow-loop-session",
        scenario_title=_SCENARIO_TITLE,
        scene_label=_SCENE_LABEL,
        base_state_version=_BASE_STATE_VERSION,
        keeper_actor_id="keeper",
        player_actor_ids=player_ids,
        max_rounds=args.rounds,
        base_url="http://127.0.0.1:11500",
        timeout_seconds=15,
        output_dir=_contract_output_dir(args.output_dir),
        shadow_preview_ack=args.shadow_preview_ack,
        drift_warning_ack=args.drift_warning_ack,
        dry_run_only=True,
        no_auto_approve=True,
        metadata={"sample": _SAMPLE_NAME, "runtime": "fake_ports_only"},
    )


def _fake_ports_for(*, output_dir: Path) -> AiSandboxShadowLoopPortSet:
    return AiSandboxShadowLoopPortSet(
        context_loader=_FakeContextLoader(),
        visible_summary_builder=_FakeVisibleSummaryBuilder(),
        dry_run_client=_FakeDryRunClient(),
        dry_run_collector=_FakeDryRunCollector(),
        synthetic_memory_store=_FakeMemoryStore(),
        read_model_builder=_FakeReadModelBuilder(),
        artifact_writer=_FakeArtifactWriter(output_dir=output_dir),
        safety_scanner=_FakeSafetyScanner(),
        db_state_probe=_FakeDbProbe(),
    )


class _FakeContextLoader:
    def load_context(
        self,
        *,
        session_id: str,
        actor_id: str,
        base_state_version: int,
    ) -> AiSandboxShadowContextReference:
        return AiSandboxShadowContextReference(
            session_id=session_id,
            actor_id=actor_id,
            base_state_version=base_state_version,
            context_fingerprint=f"fake-context-{actor_id}-{base_state_version}",
            metadata={"kind": "fake_context_reference"},
        )


class _FakeVisibleSummaryBuilder:
    def build_visible_summary(
        self,
        *,
        actor_id: str,
        round_index: int,
        context: AiSandboxShadowContextReference,
        synthetic_memory_digest: AiSandboxShadowMemoryDigest,
    ) -> AiSandboxShadowVisibleSummaryReference:
        return AiSandboxShadowVisibleSummaryReference(
            actor_id=actor_id,
            round_index=round_index,
            state_version=context.base_state_version,
            context_fingerprint=context.context_fingerprint,
            summary_fingerprint=(
                f"fake-summary-{actor_id}-{round_index}-"
                f"{synthetic_memory_digest.digest_fingerprint}"
            ),
            metadata={"kind": "fake_visible_summary"},
        )


class _FakeDryRunClient:
    def run_dry_run(
        self,
        *,
        actor_id: str,
        visible_summary: AiSandboxShadowVisibleSummaryReference,
        base_url: str,
        timeout_seconds: int,
    ) -> AiSandboxShadowDryRunPortResult:
        return AiSandboxShadowDryRunPortResult(
            sanitized_result={
                "actor_id": actor_id,
                "round_index": visible_summary.round_index,
                "visible_summary_fingerprint": visible_summary.summary_fingerprint,
                "proposal": {
                    "summary": (
                        f"{actor_id} shadow loop synthetic memory preview; "
                        "not authoritative; no DB write; human review required."
                    ),
                    "action_label": f"shadow_observe_round_{visible_summary.round_index}",
                    "rationale": "Fake-port deterministic proposal for artifact preview.",
                    "fingerprint": f"fake-proposal-{actor_id}-{visible_summary.round_index}",
                },
                "result_status": "dry_run_valid",
            },
            elapsed_ms=1,
        )


class _FakeDryRunCollector:
    def collect(
        self,
        *,
        actor_id: str,
        round_index: int,
        dry_run_result: Mapping[str, Any],
    ) -> AiSandboxShadowCollectedProposal:
        proposal = _mapping(dry_run_result.get("proposal"))
        return AiSandboxShadowCollectedProposal(
            actor_id=actor_id,
            round_index=round_index,
            summary=str(proposal.get("summary") or "fake shadow loop proposal"),
            action_label=str(proposal.get("action_label") or f"shadow_round_{round_index}"),
            rationale=str(proposal.get("rationale") or "fake-port rationale"),
            proposal_fingerprint=str(
                proposal.get("fingerprint") or f"fake-proposal-{actor_id}-{round_index}"
            ),
            validation_status="valid",
            metadata={
                "visible_summary_fingerprint": str(
                    dry_run_result.get("visible_summary_fingerprint") or ""
                )
            },
        )


class _FakeMemoryStore:
    def __init__(self) -> None:
        self._entries: list[AiSandboxShadowMemoryEntry] = []

    def digest_for_actor(self, *, actor_id: str, round_index: int) -> AiSandboxShadowMemoryDigest:
        return AiSandboxShadowMemoryDigest(
            entry_count=len(self._entries),
            character_count=sum(len(entry.summary) for entry in self._entries),
            digest_fingerprint=f"fake-digest-{actor_id}-{round_index}-{len(self._entries)}",
            budget_remaining=24 - len(self._entries),
            metadata={"kind": "fake_memory_digest"},
        )

    def append(self, entry: AiSandboxShadowMemoryEntry) -> AiSandboxShadowMemoryDigest:
        self._entries.append(entry)
        return AiSandboxShadowMemoryDigest(
            entry_count=len(self._entries),
            character_count=sum(len(item.summary) for item in self._entries),
            digest_fingerprint=f"fake-memory-{len(self._entries)}",
            budget_remaining=24 - len(self._entries),
            metadata={"kind": "fake_memory_append"},
        )


class _FakeReadModelBuilder:
    def build_read_model(self, *, plan, memory_entries):
        return {
            "mode": "fake_shadow_loop_read_model",
            "scenario_title": plan.request.scenario_title,
            "scene_label": plan.request.scene_label,
            "rounds": list(plan.expected_round_indexes),
            "memory_entry_count": len(memory_entries),
            "not_authoritative": True,
            "canonical_state_mutated": False,
            "requires_human_review": True,
        }


class _FakeArtifactWriter:
    def __init__(self, *, output_dir: Path) -> None:
        self._output_dir = output_dir

    def write_artifacts(self, *, plan, run_result, read_model):
        return replace(
            AiSandboxShadowLoopArtifactManifest.planned_for(str(self._output_dir)),
            write_status="fake_writer_planned",
        )


class _FakeSafetyScanner:
    def scan_text(self, *, text: str, field: str) -> AiSandboxShadowSafetyScanResult:
        lowered = text.casefold()
        unsafe = any(
            marker in lowered
            for marker in (
                "raw_context",
                "raw_model_output",
                "raw_provider_envelope",
                "secret_state_refs",
                "private_notes",
                "ai_player_secret_marker",
                "execute_directly",
                "mutate_state",
                "authoritative_apply",
            )
        )
        return AiSandboxShadowSafetyScanResult(is_safe=not unsafe, violations=())


class _FakeDbProbe:
    def snapshot(self, *, session_id: str) -> AiSandboxShadowLoopDbProbeSnapshot:
        return AiSandboxShadowLoopDbProbeSnapshot(
            state_version=_BASE_STATE_VERSION,
            draft_count=0,
            reviewed_count=0,
            authoritative_count=0,
            fingerprint=f"fake-db-{session_id}",
        )


def _contract_output_dir(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return "build-artifacts/local-model-baseline/phase15q"
    return str(path).replace("\\", "/")


def _unsafe_output_dir(value: str) -> bool:
    parts = Path(value).parts
    return ".." in parts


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
        "mode": "fake_shadow_loop_preview",
    }


if __name__ == "__main__":
    raise SystemExit(main())
