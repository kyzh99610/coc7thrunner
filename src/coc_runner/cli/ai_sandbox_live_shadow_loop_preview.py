from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import urlparse

from coc_runner.application.ai_sandbox_live_shadow_loop_adapters import (
    AiSandboxLiveArtifactWritePlan,
    AiSandboxLiveCollectedProposal,
    AiSandboxLiveContextRef,
    AiSandboxLiveDbProbeSnapshot,
    AiSandboxLiveDryRunRequest,
    AiSandboxLiveDryRunResult,
    AiSandboxLiveDryRunStatus,
    AiSandboxLiveSafetyScanResult,
    AiSandboxLiveShadowLoopRequest,
    AiSandboxLiveSyntheticMemoryDigest,
    AiSandboxLiveVisibleSummaryRef,
)
from coc_runner.application.ai_sandbox_live_shadow_loop_service import (
    AiSandboxLiveShadowLoopAdapterSet,
    AiSandboxLiveShadowLoopService,
    AiSandboxLiveShadowLoopServiceResult,
)
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_shadow_loop_artifacts import (
    AiSandboxShadowLoopArtifactPolicy,
)


JsonObject = dict[str, Any]

_SAMPLE_NAME = "fog-hotel-live-fake"
_SCENARIO_TITLE = "雾港旅店的低语"
_SCENE_LABEL = "旅店账房"
_BASE_STATE_VERSION = 2
_FAKE_DB_URL = "sqlite:///fake-live-shadow-loop.db"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only fake live-adapter AI sandbox shadow loop artifact preview. "
            "This command does not read DB state, call models, contact providers, "
            "invoke existing CLIs, approve, enqueue review, or run table automation."
        )
    )
    parser.add_argument("--sample", required=True)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--base-url")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--shadow-preview-ack", action="store_true")
    parser.add_argument("--drift-warning-ack", action="store_true")
    parser.add_argument("--allow-localhost-provider", action="store_true")
    return parser


def run_ai_sandbox_live_shadow_loop_preview(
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
    adapters = _fake_adapters_for(output_dir=output_dir)
    service_result = AiSandboxLiveShadowLoopService().run(
        request=request,
        adapters=adapters,
    )
    artifact_result = _write_live_artifacts(
        service_result=service_result,
        output_dir=output_dir,
        title="AI Sandbox Live Shadow Loop Preview",
    )
    if not artifact_result["success"]:
        _write_json(errors, artifact_result)
        return 2

    _write_json(
        output,
        {
            "ok": True,
            "success": True,
            "sample": args.sample,
            "rounds": args.rounds,
            "players": args.players,
            "stop_reason": service_result.stop_reason.value,
            "canonical_state_mutated": False,
            "not_authoritative": True,
            "requires_human_review": True,
            "db_unchanged": service_result.db_unchanged,
            "localhost_base_url_boundary": True,
            "outputs": artifact_result["files"],
            "file_sizes": artifact_result["file_sizes"],
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_live_shadow_loop_preview(argv)


class _FakeDbProbe:
    def snapshot(self, *, session_id: str) -> AiSandboxLiveDbProbeSnapshot:
        return AiSandboxLiveDbProbeSnapshot(
            state_version=_BASE_STATE_VERSION,
            draft_count=0,
            reviewed_count=0,
            authoritative_count=0,
            fingerprint=f"fake-live-db-{session_id}",
        )


class _FakeContextLoader:
    def load_context(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
        actor_id: str,
        role: AiSandboxActorRole,
    ) -> AiSandboxLiveContextRef:
        return AiSandboxLiveContextRef(
            session_id=request.session_id,
            actor_id=actor_id,
            role=role,
            base_state_version=request.base_state_version,
            context_fingerprint=f"fake-live-context-{actor_id}-{request.base_state_version}",
            state_version=request.base_state_version,
            log_metadata={"kind": "live_adapter_fake_context"},
        )


class _FakeVisibleSummaryBuilder:
    def build_visible_summary(
        self,
        *,
        context: AiSandboxLiveContextRef,
        round_index: int,
        synthetic_memory_digest: AiSandboxLiveSyntheticMemoryDigest,
    ) -> AiSandboxLiveVisibleSummaryRef:
        return AiSandboxLiveVisibleSummaryRef(
            actor_id=context.actor_id,
            role=context.role,
            round_index=round_index,
            state_version=context.state_version,
            context_fingerprint=context.context_fingerprint,
            summary_fingerprint=(
                f"fake-live-summary-{context.actor_id}-{round_index}-"
                f"{synthetic_memory_digest.memory_fingerprint}"
            ),
            synthetic_memory_fingerprint=synthetic_memory_digest.memory_fingerprint,
            log_metadata={"kind": "live_adapter_fake_visible_summary"},
        )


class _FakeDryRunClient:
    def run_dry_run(
        self,
        *,
        request: AiSandboxLiveDryRunRequest,
    ) -> AiSandboxLiveDryRunResult:
        return AiSandboxLiveDryRunResult(
            status=AiSandboxLiveDryRunStatus.COMPLETED,
            sanitized_result={
                "mode": "live-adapter-fake",
                "actor_id": request.actor_id,
                "round_index": request.round_index,
                "visible_summary_fingerprint": request.visible_summary_fingerprint,
                "synthetic_memory_fingerprint": request.synthetic_memory_fingerprint,
                "dry_run_only": request.dry_run_only,
                "no_auto_approve": request.no_auto_approve,
                "no_table_loop": request.no_table_loop,
                "proposal": {
                    "summary": (
                        f"{request.actor_id} live-adapter-fake shadow loop proposal. "
                        "Synthetic memory only; not authoritative; no DB write; "
                        "no model call; no auto approve; no table-loop; "
                        "human review required."
                    ),
                    "action_label": f"live_fake_shadow_round_{request.round_index}",
                    "rationale": "Deterministic fake adapter result for artifact preview.",
                    "fingerprint": f"live-fake-proposal-{request.actor_id}-{request.round_index}",
                },
            },
            elapsed_ms=1,
            proposal_fingerprint=f"live-fake-proposal-{request.actor_id}-{request.round_index}",
        )


class _FakeDryRunCollector:
    def collect(
        self,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
        dry_run_result: Mapping[str, Any],
    ) -> AiSandboxLiveCollectedProposal:
        proposal = _mapping(dry_run_result.get("proposal"))
        return AiSandboxLiveCollectedProposal(
            actor_id=actor_id,
            role=role,
            round_index=round_index,
            summary=str(proposal.get("summary") or "live-adapter-fake proposal"),
            action_label=str(proposal.get("action_label") or f"shadow_round_{round_index}"),
            rationale_summary=str(proposal.get("rationale") or "fake adapter rationale"),
            proposal_fingerprint=str(
                proposal.get("fingerprint")
                or f"live-fake-proposal-{actor_id}-{round_index}"
            ),
            validation_status="valid",
            warnings=("live_adapter_fake",),
        )


class _FakeSyntheticMemory:
    def __init__(self) -> None:
        self._count = 0
        self._characters = 0

    def digest_for_actor(
        self,
        *,
        actor_id: str,
        role: AiSandboxActorRole,
        round_index: int,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        return AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint=f"live-fake-memory-{actor_id}-{round_index}-{self._count}",
            visible_public_count=self._count,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=self._characters,
            budget_remaining=24 - self._count,
            drift_risk_level="low",
            log_metadata={"kind": "live_adapter_fake_digest"},
        )

    def append_proposal(
        self,
        proposal: AiSandboxLiveCollectedProposal,
    ) -> AiSandboxLiveSyntheticMemoryDigest:
        self._count += 1
        self._characters += len(proposal.summary)
        return AiSandboxLiveSyntheticMemoryDigest(
            memory_fingerprint=f"live-fake-memory-after-{self._count}",
            visible_public_count=self._count,
            keeper_only_count=0,
            actor_private_count=0,
            character_count=self._characters,
            budget_remaining=24 - self._count,
            drift_risk_level="low",
            log_metadata={"kind": "live_adapter_fake_append"},
        )


class _FakeArtifactWriter:
    def __init__(self, *, output_dir: Path) -> None:
        self._output_dir = output_dir

    def plan_artifacts(
        self,
        *,
        request: AiSandboxLiveShadowLoopRequest,
    ) -> AiSandboxLiveArtifactWritePlan:
        return AiSandboxLiveArtifactWritePlan.planned_for(str(self._output_dir))


class _FakeSafetyScanner:
    def scan_text(self, *, text: str, field: str) -> AiSandboxLiveSafetyScanResult:
        lowered = text.casefold()
        markers = tuple(
            marker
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
            if marker in lowered
        )
        return AiSandboxLiveSafetyScanResult(
            is_safe=not markers,
            violation_codes=markers,
            marker_counts={marker: lowered.count(marker) for marker in markers},
            sanitized_summary="safe" if not markers else "redacted",
        )


def _fake_adapters_for(*, output_dir: Path) -> AiSandboxLiveShadowLoopAdapterSet:
    return AiSandboxLiveShadowLoopAdapterSet(
        context_loader=_FakeContextLoader(),
        visible_summary_builder=_FakeVisibleSummaryBuilder(),
        dry_run_client=_FakeDryRunClient(),
        dry_run_collector=_FakeDryRunCollector(),
        synthetic_memory=_FakeSyntheticMemory(),
        db_probe=_FakeDbProbe(),
        artifact_writer=_FakeArtifactWriter(output_dir=output_dir),
        safety_scanner=_FakeSafetyScanner(),
    )


def _request_from_args(args: argparse.Namespace) -> AiSandboxLiveShadowLoopRequest:
    player_ids = tuple(f"ai-investigator-{index}" for index in range(1, args.players + 1))
    return AiSandboxLiveShadowLoopRequest.build(
        db_url=_FAKE_DB_URL,
        session_id="fake-live-shadow-loop-session",
        scenario_title=_SCENARIO_TITLE,
        scene_label=_SCENE_LABEL,
        base_state_version=_BASE_STATE_VERSION,
        keeper_actor_id="keeper",
        player_actor_ids=player_ids,
        max_rounds=args.rounds,
        base_url=args.base_url,
        timeout_seconds=15,
        output_dir=_contract_output_dir(args.output_dir),
        shadow_preview_ack=args.shadow_preview_ack,
        drift_warning_ack=args.drift_warning_ack,
        allow_localhost_provider=args.allow_localhost_provider,
        dry_run_only=True,
        no_auto_approve=True,
        no_table_loop=True,
        no_review_enqueue=True,
        metadata={
            "sample": _SAMPLE_NAME,
            "mode": "live-adapter-fake",
            "localhost_boundary": "localhost base URL only",
        },
    )


def _write_live_artifacts(
    *,
    service_result: AiSandboxLiveShadowLoopServiceResult,
    output_dir: Path,
    title: str,
) -> JsonObject:
    bundle = _LiveArtifactBundle.for_output_dir(output_dir)
    payload = _json_payload(service_result)
    markdown = _markdown_report(service_result=service_result, title=title)
    html_report = _html_report(service_result=service_result, title=title)
    run_summary = _run_summary(service_result)
    smoke_placeholder = _smoke_placeholder_payload(service_result, bundle=bundle)
    generated_text = "\n".join(
        (
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            markdown,
            html_report,
            run_summary,
            json.dumps(smoke_placeholder, ensure_ascii=False, sort_keys=True),
        )
    )
    scan_ok, markers = AiSandboxShadowLoopArtifactPolicy().scan_text(generated_text)
    bundle.output_dir.mkdir(parents=True, exist_ok=True)
    if not scan_ok:
        bundle.run_summary_markdown.write_text(
            _safe_failure_summary(markers),
            encoding="utf-8",
        )
        return {
            "ok": False,
            "success": False,
            "code": "live_shadow_loop_artifact_safety_stop",
            "warnings": list(markers),
            "files": _bundle_files(bundle),
            "file_sizes": {
                "run_summary_markdown": bundle.run_summary_markdown.stat().st_size,
            },
        }

    _write_json_file(bundle.read_model_json, payload)
    bundle.preview_markdown.write_text(markdown, encoding="utf-8")
    bundle.report_html.write_text(html_report, encoding="utf-8")
    bundle.run_summary_markdown.write_text(run_summary, encoding="utf-8")
    _write_json_file(bundle.smoke_placeholder_json, smoke_placeholder)
    return {
        "ok": True,
        "success": True,
        "files": _bundle_files(bundle),
        "file_sizes": {
            "read_model_json": bundle.read_model_json.stat().st_size,
            "preview_markdown": bundle.preview_markdown.stat().st_size,
            "report_html": bundle.report_html.stat().st_size,
            "run_summary_markdown": bundle.run_summary_markdown.stat().st_size,
            "smoke_placeholder_json": bundle.smoke_placeholder_json.stat().st_size,
        },
        "safety_scan_passed": True,
    }


class _LiveArtifactBundle:
    def __init__(
        self,
        *,
        output_dir: Path,
        read_model_json: Path,
        preview_markdown: Path,
        report_html: Path,
        run_summary_markdown: Path,
        smoke_placeholder_json: Path,
    ) -> None:
        self.output_dir = output_dir
        self.read_model_json = read_model_json
        self.preview_markdown = preview_markdown
        self.report_html = report_html
        self.run_summary_markdown = run_summary_markdown
        self.smoke_placeholder_json = smoke_placeholder_json

    @classmethod
    def for_output_dir(cls, output_dir: Path | str) -> "_LiveArtifactBundle":
        root = Path(output_dir)
        return cls(
            output_dir=root,
            read_model_json=root / "live-shadow-loop-read-model.json",
            preview_markdown=root / "live-shadow-loop-preview.md",
            report_html=root / "live-shadow-loop-report.html",
            run_summary_markdown=root / "live-shadow-loop-run-summary.md",
            smoke_placeholder_json=root / "live-shadow-loop-smoke-placeholder.json",
        )


def _json_payload(service_result: AiSandboxLiveShadowLoopServiceResult) -> JsonObject:
    request = service_result.request
    return {
        "mode": "live-adapter-fake",
        "scenario_title": request.scenario_title,
        "scene_label": request.scene_label,
        "base_state_version": request.base_state_version,
        "max_rounds": request.max_rounds,
        "rounds_completed": service_result.rounds_completed,
        "stop_reason": service_result.stop_reason.value,
        "canonical_state_mutated": False,
        "not_authoritative": True,
        "requires_human_review": True,
        "db_unchanged": service_result.db_unchanged,
        "localhost_base_url_boundary": True,
        "boundary": {
            "live_adapter_fake": True,
            "shadow_loop": True,
            "synthetic_memory": True,
            "no_db_write": True,
            "no_model_call": True,
            "no_auto_approve": True,
            "no_table_loop": True,
        },
        "actor_steps": [
            {
                "round_index": trace.round_index,
                "actor_id": trace.actor_id,
                "role": trace.role.value,
                "status": trace.status.value,
                "stop_reason": trace.stop_reason.value if trace.stop_reason else None,
                "context_fingerprint": trace.context_fingerprint,
                "summary_fingerprint": trace.summary_fingerprint,
                "synthetic_memory_fingerprint": trace.synthetic_memory_fingerprint,
                "proposal_fingerprint": trace.proposal_fingerprint,
                "warnings": list(trace.warnings),
            }
            for trace in service_result.trace.actor_traces
        ],
        "trace": _trace_summary(service_result),
        "artifact_plan": _artifact_plan_payload(service_result),
    }


def _markdown_report(
    *,
    service_result: AiSandboxLiveShadowLoopServiceResult,
    title: str,
) -> str:
    request = service_result.request
    lines = [
        f"# {_markdown_text(title)}",
        "",
        (
            "> Dev-only live-adapter-fake shadow loop artifact. Not authoritative. "
            "No DB write. No model call. No auto approve. No table-loop."
        ),
        "",
        f"- Scenario: {_markdown_text(request.scenario_title)}",
        f"- Scene: {_markdown_text(request.scene_label)}",
        f"- Base state version: {request.base_state_version}",
        f"- Max rounds: {request.max_rounds}",
        f"- Rounds completed: {service_result.rounds_completed}",
        f"- Stop reason: {service_result.stop_reason.value}",
        f"- DB unchanged: {str(service_result.db_unchanged).lower()}",
        "- canonical_state_mutated=false",
        "- not_authoritative=true",
        "- requires_human_review=true",
        "- localhost base URL boundary: true",
        "",
        "## Shadow Loop Trace",
        "",
    ]
    for round_index in sorted({trace.round_index for trace in service_result.trace.actor_traces}):
        lines.append(f"### Round {round_index}")
        for trace in [
            item
            for item in service_result.trace.actor_traces
            if item.round_index == round_index
        ]:
            lines.append(
                "- "
                f"{_markdown_text(trace.actor_id)} "
                f"({trace.role.value}) "
                f"status={trace.status.value} "
                f"stop={trace.stop_reason.value if trace.stop_reason else 'none'} "
                "live-adapter-fake / synthetic memory / not authoritative"
            )
        lines.append("")
    lines.extend(
        [
            "## Safety",
            "",
            "- live-adapter-fake: true",
            "- shadow loop: true",
            "- synthetic memory: true",
            "- not_authoritative: true",
            "- requires_human_review: true",
            "- no DB write",
            "- no model call",
            "- no auto approve",
            "- no table-loop",
            "",
        ]
    )
    return "\n".join(lines)


def _html_report(
    *,
    service_result: AiSandboxLiveShadowLoopServiceResult,
    title: str,
) -> str:
    request = service_result.request
    cards = (
        _summary_card("live-adapter-fake", "true"),
        _summary_card("not authoritative", "true"),
        _summary_card("no DB write", "true"),
        _summary_card("no model call", "true"),
        _summary_card("no auto approve", "true"),
        _summary_card("no table-loop", "true"),
        _summary_card("stop reason", service_result.stop_reason.value),
        _summary_card("rounds completed", str(service_result.rounds_completed)),
    )
    round_cards = "\n".join(
        _round_card(round_index, service_result.trace.actor_traces)
        for round_index in sorted({trace.round_index for trace in service_result.trace.actor_traces})
    )
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{_e(title)}</title>",
            f"<style>{_CSS}</style>",
            "</head>",
            "<body>",
            '<main class="shell">',
            '<section class="hero">',
            "<p>Dev-only · live-adapter-fake · shadow loop artifact</p>",
            f"<h1>{_e(title)}</h1>",
            (
                "<strong>AI Sandbox Shadow Loop Preview</strong>"
                "<span>synthetic memory；not authoritative；no DB write；"
                "no model call；no auto approve；no table-loop；"
                "localhost base URL boundary only。</span>"
            ),
            "</section>",
            '<section class="summary-grid">',
            *cards,
            "</section>",
            '<section class="panel">',
            "<h2>Scenario</h2>",
            f"<p>{_e(request.scenario_title)} · {_e(request.scene_label)}</p>",
            f"<p>Base state version: {_e(request.base_state_version)}</p>",
            "</section>",
            '<section class="panel safety">',
            "<h2>Safety</h2>",
            "<ul>",
            "<li>canonical_state_mutated=false</li>",
            "<li>not_authoritative=true</li>",
            "<li>requires_human_review=true</li>",
            "<li>Artifacts only under build-artifacts.</li>",
            "</ul>",
            "</section>",
            '<section class="panel">',
            "<h2>Shadow Loop Trace</h2>",
            round_cards,
            "</section>",
            '<details class="panel">',
            "<summary>Trace metadata (sanitized)</summary>",
            "<pre>",
            _e(json.dumps(_trace_summary(service_result), ensure_ascii=False, sort_keys=True)),
            "</pre>",
            "</details>",
            "</main>",
            "</body>",
            "</html>",
            "",
        )
    )


def _round_card(round_index: int, actor_traces: Sequence[Any]) -> str:
    lines = []
    for trace in [item for item in actor_traces if item.round_index == round_index]:
        lines.append(
            "<li>"
            f"<strong>{_e(trace.actor_id)}</strong> "
            f"<span>{_e(trace.role.value)}</span> "
            f"<code>{_e(trace.status.value)}</code> "
            "live-adapter-fake / synthetic memory / not authoritative"
            "</li>"
        )
    return (
        '<article class="round-card">'
        f"<h3>Round {_e(round_index)}</h3>"
        f"<ul>{''.join(lines)}</ul>"
        "</article>"
    )


def _summary_card(label: str, value: str) -> str:
    return (
        '<article class="summary-card">'
        f"<span>{_e(label)}</span>"
        f"<strong>{_e(value)}</strong>"
        "</article>"
    )


def _run_summary(service_result: AiSandboxLiveShadowLoopServiceResult) -> str:
    return "\n".join(
        (
            "# Live Shadow Loop Run Summary",
            "",
            f"- success: {service_result.stop_reason.value == 'max_rounds_reached'}",
            f"- stop_reason: {service_result.stop_reason.value}",
            f"- rounds_completed: {service_result.rounds_completed}",
            f"- db_unchanged: {str(service_result.db_unchanged).lower()}",
            "- live-adapter-fake: true",
            "- shadow loop: true",
            "- synthetic memory: true",
            "- no DB write",
            "- no model call",
            "- no auto approve",
            "- no table-loop",
            "",
        )
    )


def _smoke_placeholder_payload(
    service_result: AiSandboxLiveShadowLoopServiceResult,
    *,
    bundle: _LiveArtifactBundle,
) -> JsonObject:
    return {
        "success": None,
        "kind": "live_shadow_loop_smoke_placeholder",
        "mode": "live-adapter-fake",
        "html_path": str(bundle.report_html),
        "stop_reason": service_result.stop_reason.value,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "requires_human_review": True,
        "localhost_base_url_boundary": True,
    }


def _trace_summary(service_result: AiSandboxLiveShadowLoopServiceResult) -> JsonObject:
    return {
        "events": list(service_result.trace.events),
        "stop_reason": service_result.trace.stop_reason.value,
        "adapter_call_counts": dict(service_result.trace.adapter_call_counts),
        "db_unchanged": service_result.trace.db_unchanged,
        "round_count": len(service_result.trace.round_traces),
    }


def _artifact_plan_payload(
    service_result: AiSandboxLiveShadowLoopServiceResult,
) -> JsonObject | None:
    plan = service_result.artifact_plan
    if plan is None:
        return None
    return {
        "output_dir": plan.output_dir,
        "read_model_json_path": plan.read_model_json_path,
        "markdown_path": plan.markdown_path,
        "html_path": plan.html_path,
        "run_summary_path": plan.run_summary_path,
        "smoke_placeholder_path": plan.smoke_placeholder_path,
    }


def _validate_args(args: argparse.Namespace) -> JsonObject | None:
    if args.sample != _SAMPLE_NAME:
        return _error("unknown_sample", f"Unknown sample: {args.sample}", "sample")
    if args.rounds < 1 or args.rounds > 2:
        return _error("invalid_rounds", "rounds must be between 1 and 2.", "rounds")
    if args.players < 1 or args.players > 4:
        return _error("invalid_players", "players must be between 1 and 4.", "players")
    if not args.base_url:
        return _error("base_url_required", "--base-url is required.", "base_url")
    if not _is_localhost_url(args.base_url):
        return _error("non_localhost_base_url", "base-url must be localhost.", "base_url")
    if not args.allow_localhost_provider:
        return _error(
            "allow_localhost_provider_required",
            "Fake live shadow loop preview requires --allow-localhost-provider.",
            "allow_localhost_provider",
        )
    if not args.shadow_preview_ack:
        return _error(
            "shadow_preview_ack_required",
            "Fake live shadow loop preview requires --shadow-preview-ack.",
            "shadow_preview_ack",
        )
    if not args.drift_warning_ack:
        return _error(
            "drift_warning_ack_required",
            "Fake live shadow loop preview requires --drift-warning-ack.",
            "drift_warning_ack",
        )
    if _unsafe_output_dir(args.output_dir):
        return _error(
            "unsafe_output_dir",
            "output-dir must not contain parent traversal.",
            "output_dir",
        )
    return None


def _is_localhost_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and (parsed.hostname or "").lower() in {
        "127.0.0.1",
        "localhost",
        "::1",
    }


def _contract_output_dir(value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return "build-artifacts/local-model-baseline/phase15w"
    return str(path).replace("\\", "/")


def _unsafe_output_dir(value: str) -> bool:
    return ".." in Path(value).parts


def _bundle_files(bundle: _LiveArtifactBundle) -> JsonObject:
    return {
        "read_model_json": str(bundle.read_model_json),
        "preview_markdown": str(bundle.preview_markdown),
        "report_html": str(bundle.report_html),
        "run_summary_markdown": str(bundle.run_summary_markdown),
        "smoke_placeholder_json": str(bundle.smoke_placeholder_json),
    }


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _markdown_text(value: Any) -> str:
    return str(value).replace("<", "&lt;").replace(">", "&gt;")


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _write_json_file(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _write_json(stream: TextIO, payload: JsonObject) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _safe_failure_summary(markers: Sequence[str]) -> str:
    return "\n".join(
        (
            "# Live Shadow Loop Artifact Safety Stop",
            "",
            "Unsafe marker scan failed. Full artifacts were not written.",
            "",
            f"- marker_count: {len(set(markers))}",
            "- canonical_state_mutated=false",
            "- not_authoritative=true",
            "- no DB write",
            "- no model call",
            "- no auto approve",
            "",
        )
    )


def _error(code: str, message: str, field: str) -> JsonObject:
    return {
        "ok": False,
        "code": code,
        "message": message,
        "field": field,
        "mode": "live_adapter_fake_shadow_loop_preview",
    }


_CSS = """
:root {
  --paper: #f5ecd8;
  --ink: #211915;
  --muted: #735f50;
  --line: #d0b78b;
  --panel: rgba(255, 252, 243, 0.94);
}
* { box-sizing: border-box; }
body {
  margin: 0;
  min-height: 100vh;
  color: var(--ink);
  background:
    radial-gradient(circle at 12% 8%, rgba(54, 91, 118, 0.24), transparent 28rem),
    linear-gradient(135deg, #f9f0dc 0%, #d8c097 100%);
  font-family: "Noto Serif SC", "Source Han Serif SC", Georgia, serif;
}
.shell { width: min(1120px, calc(100vw - 32px)); margin: 0 auto; padding: 30px 0 48px; }
.hero, .panel, .summary-card, .round-card {
  border: 1px solid var(--line);
  background: var(--panel);
  box-shadow: 0 18px 52px rgba(61, 44, 21, 0.12);
}
.hero { padding: 28px; border-radius: 28px; }
.hero p { margin: 0 0 8px; color: var(--muted); font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; }
h1 { margin: 0 0 14px; font-size: clamp(2.1rem, 5vw, 4.4rem); line-height: 0.95; }
.hero strong, .hero span { display: block; line-height: 1.6; }
.summary-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin: 18px 0; }
.summary-card { min-width: 0; padding: 15px; border-radius: 18px; }
.summary-card span { display: block; color: var(--muted); font-weight: 800; font-size: 0.76rem; text-transform: uppercase; }
.summary-card strong { display: block; margin-top: 7px; overflow-wrap: anywhere; }
.panel { margin-top: 18px; padding: 20px; border-radius: 22px; }
.safety { border-color: rgba(42, 103, 62, 0.38); }
.round-card { margin-top: 12px; padding: 16px; border-radius: 18px; }
li, p, pre, code { overflow-wrap: anywhere; }
pre { white-space: pre-wrap; padding: 12px; border-radius: 14px; background: rgba(0, 0, 0, 0.06); }
@media (max-width: 840px) { .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 520px) { .summary-grid { grid-template-columns: 1fr; } }
"""


if __name__ == "__main__":
    raise SystemExit(main())
