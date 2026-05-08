from __future__ import annotations

import argparse
import io
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_provider_contracts import JsonObject
from coc_runner.application.ai_sandbox_dry_run_collector import (
    build_sandbox_read_model_from_dry_runs,
)
from coc_runner.application.ai_sandbox_run_read_model import (
    AiSandboxRunReadModel,
    AiSandboxStopReason,
)
from coc_runner.application.ai_turn_loop_service import (
    LocalAiProviderSettings,
    LocalHttpClient,
    LocalHttpTurnRequest,
    LocalHttpTurnResponse,
    LocalProviderConfigurationError,
    LocalhostHttpClient,
    validate_local_provider_base_url,
)
from coc_runner.cli.ai_sandbox_preview import (
    render_markdown_preview,
    render_stdout_preview,
)
from coc_runner.cli.local_provider_smoke import (
    DEFAULT_DB_URL,
    run_manual_local_provider_smoke,
)
from coc_runner.cli.local_visible_summary_export import (
    run_local_visible_summary_export,
)


SummaryExportRunner = Callable[..., int]
SmokeRunner = Callable[..., int]
HttpClientFactory = Callable[[], LocalHttpClient]

DEFAULT_ARTIFACT_DIR = "build-artifacts/local-model-baseline/phase13d"


@dataclass(frozen=True)
class _TurnSpec:
    role: str
    actor_id: str | None


@dataclass(frozen=True)
class _TurnArtifact:
    spec: _TurnSpec
    summary_path: Path
    dry_run_path: Path
    summary_metadata: JsonObject
    dry_run_result: JsonObject
    smoke_exit_code: int


class _InlineVisibleSummaryHttpClient:
    def __init__(
        self,
        inner: LocalHttpClient,
        *,
        visible_summary: JsonObject,
    ) -> None:
        self._inner = inner
        self._visible_summary = visible_summary

    def post_json(self, request: LocalHttpTurnRequest) -> LocalHttpTurnResponse:
        body = dict(request.body)
        body["visible_summary"] = self._visible_summary
        return self._inner.post_json(
            LocalHttpTurnRequest(
                url=request.url,
                method=request.method,
                headers=dict(request.headers),
                body=body,
                timeout_seconds=request.timeout_seconds,
                envelope_fingerprint=request.envelope_fingerprint,
                provider_name=request.provider_name,
            )
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only live AI sandbox dry-run preview. This command exports "
            "generated visible summaries, calls an already-running localhost shim through "
            "the manual dry-run path, and renders a sandbox battle report. It does not "
            "start local model servers, write DB state, enqueue review, approve, or run "
            "table-loop automation."
        )
    )
    parser.add_argument("--db-url", default=DEFAULT_DB_URL)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--scenario-title", required=True)
    parser.add_argument("--scene-label", default="")
    parser.add_argument("--state-version", type=int, required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--endpoint-path", default="/generate")
    parser.add_argument("--keeper", action="store_true")
    parser.add_argument("--player", action="append", default=[])
    parser.add_argument("--artifact-dir", default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument("--output", help="Optional markdown preview output path.")
    parser.add_argument("--json-output", help="Optional sanitized JSON read model output path.")
    parser.add_argument("--timeout-seconds", type=float, default=15.0)
    return parser


def run_ai_sandbox_live_preview(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    summary_export_runner: SummaryExportRunner = run_local_visible_summary_export,
    smoke_runner: SmokeRunner = run_manual_local_provider_smoke,
    session_service_factory: Any | None = None,
    http_client_factory: HttpClientFactory | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    validation_error = _validate_args(args)
    if validation_error is not None:
        _write_json(errors, validation_error)
        return 2

    artifact_dir = Path(args.artifact_dir)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    specs = _turn_specs(args)
    artifacts: list[_TurnArtifact] = []
    dry_run_results: list[JsonObject] = []
    smoke_failed = False

    for turn_index, spec in enumerate(specs, start=1):
        summary_path = artifact_dir / f"{_turn_slug(spec)}-visible-summary.json"
        dry_run_path = artifact_dir / f"{turn_index:02d}-{_turn_slug(spec)}-dry-run.json"

        summary_result = _export_visible_summary(
            args=args,
            spec=spec,
            summary_path=summary_path,
            summary_export_runner=summary_export_runner,
            session_service_factory=session_service_factory,
        )
        if summary_result["exit_code"] != 0:
            _write_json(errors, summary_result["error"])
            return 1

        summary_payload = _read_json_object(summary_path)
        smoke_result = _run_smoke_dry_run(
            args=args,
            spec=spec,
            summary_payload=summary_payload,
            smoke_runner=smoke_runner,
            session_service_factory=session_service_factory,
            http_client_factory=http_client_factory,
        )
        dry_run_payload = _attach_visible_summary_metadata(
            smoke_result["payload"],
            summary_payload,
        )
        _write_text(
            dry_run_path,
            json.dumps(dry_run_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        )

        artifacts.append(
            _TurnArtifact(
                spec=spec,
                summary_path=summary_path,
                dry_run_path=dry_run_path,
                summary_metadata=summary_result["metadata"],
                dry_run_result=dry_run_payload,
                smoke_exit_code=smoke_result["exit_code"],
            )
        )
        dry_run_results.append(dry_run_payload)
        if smoke_result["exit_code"] != 0:
            smoke_failed = True

        current_model = _build_read_model(args=args, dry_run_results=dry_run_results)
        if _should_stop_after_turn(current_model) or smoke_failed:
            break

    read_model = _build_read_model(args=args, dry_run_results=dry_run_results)
    output.write(_summary_header(read_model, artifacts=artifacts))
    output.write(render_stdout_preview(read_model))
    output.write("\n")

    if args.output:
        _write_text(
            Path(args.output),
            _markdown_with_artifacts(read_model, artifacts=artifacts),
        )
    if args.json_output:
        _write_text(
            Path(args.json_output),
            json.dumps(
                _read_model_payload(read_model, artifacts=artifacts),
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n",
        )

    return _exit_code_for(read_model, smoke_failed=smoke_failed)


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_live_preview(argv)


def _validate_args(args: argparse.Namespace) -> JsonObject | None:
    if not args.keeper and not any(str(player).strip() for player in args.player):
        return _error_payload(
            code="sandbox_live_preview_turn_required",
            message="Pass --keeper and/or at least one --player actor id.",
            field="keeper",
        )
    if args.timeout_seconds <= 0:
        return _error_payload(
            code="sandbox_live_preview_timeout_invalid",
            message="--timeout-seconds must be greater than zero.",
            field="timeout_seconds",
        )
    try:
        validate_local_provider_base_url(
            LocalAiProviderSettings(
                enabled=True,
                base_url=args.base_url,
                endpoint_path=args.endpoint_path,
                timeout_seconds=args.timeout_seconds,
                allow_network=True,
            )
        )
    except LocalProviderConfigurationError as exc:
        return _error_payload(
            code=exc.code,
            message=exc.message,
            field=exc.field,
        )
    return None


def _turn_specs(args: argparse.Namespace) -> list[_TurnSpec]:
    specs: list[_TurnSpec] = []
    if args.keeper:
        specs.append(_TurnSpec(role="keeper", actor_id=None))
    specs.extend(
        _TurnSpec(role="player", actor_id=str(actor_id).strip())
        for actor_id in args.player
        if str(actor_id).strip()
    )
    return specs


def _export_visible_summary(
    *,
    args: argparse.Namespace,
    spec: _TurnSpec,
    summary_path: Path,
    summary_export_runner: SummaryExportRunner,
    session_service_factory: Any | None,
) -> JsonObject:
    stdout = io.StringIO()
    export_args = [
        "--db-url",
        args.db_url,
        "--session-id",
        args.session_id,
        "--role",
        spec.role,
        "--output",
        str(summary_path),
        "--overwrite",
        "--print-metadata",
        "--expected-state-version",
        str(args.state_version),
    ]
    if spec.actor_id:
        export_args.extend(["--actor-id", spec.actor_id])
    exit_code = summary_export_runner(
        export_args,
        session_service_factory=session_service_factory,
        stdout=stdout,
    )
    metadata = _parse_json_output(stdout.getvalue(), field="visible_summary_export")
    if exit_code != 0:
        return {
            "exit_code": exit_code,
            "metadata": metadata,
            "error": _error_payload(
                code="sandbox_live_preview_summary_export_failed",
                message="Generated visible-summary export failed.",
                field="visible_summary_export",
                details=_safe_error_details(metadata),
            ),
        }
    return {"exit_code": 0, "metadata": metadata, "error": None}


def _run_smoke_dry_run(
    *,
    args: argparse.Namespace,
    spec: _TurnSpec,
    summary_payload: JsonObject,
    smoke_runner: SmokeRunner,
    session_service_factory: Any | None,
    http_client_factory: HttpClientFactory | None,
) -> JsonObject:
    stdout = io.StringIO()
    smoke_args = [
        "--db-url",
        args.db_url,
        "--session-id",
        args.session_id,
        "--role",
        spec.role,
        "--base-url",
        args.base_url,
        "--endpoint-path",
        args.endpoint_path,
        "--allow-network",
        "--print-status",
        "--timeout-seconds",
        str(args.timeout_seconds),
        "--expected-state-version",
        str(args.state_version),
    ]
    if spec.actor_id:
        smoke_args.extend(["--actor-id", spec.actor_id])

    def visible_summary_http_client_factory() -> LocalHttpClient:
        inner = http_client_factory() if http_client_factory is not None else LocalhostHttpClient()
        return _InlineVisibleSummaryHttpClient(
            inner,
            visible_summary=summary_payload,
        )

    exit_code = smoke_runner(
        smoke_args,
        session_service_factory=session_service_factory,
        http_client_factory=visible_summary_http_client_factory,
        stdout=stdout,
    )
    payload = _parse_json_output(stdout.getvalue(), field="local_provider_smoke")
    return {"exit_code": exit_code, "payload": payload}


def _build_read_model(
    *,
    args: argparse.Namespace,
    dry_run_results: Sequence[JsonObject],
) -> AiSandboxRunReadModel:
    return build_sandbox_read_model_from_dry_runs(
        session_id=args.session_id,
        scenario_title=args.scenario_title,
        scene_label=args.scene_label,
        state_version=args.state_version,
        dry_run_results=dry_run_results,
    )


def _attach_visible_summary_metadata(
    payload: JsonObject,
    summary_payload: JsonObject,
) -> JsonObject:
    enriched = dict(payload)
    summary_fingerprint = summary_payload.get("summary_fingerprint")
    if isinstance(summary_fingerprint, str) and summary_fingerprint:
        enriched["visible_summary_fingerprint"] = summary_fingerprint
        enriched["visible_summary"] = {
            "summary_fingerprint": summary_fingerprint,
            "summary_length": len(str(summary_payload.get("summary_text") or "")),
            "source_scope": list(summary_payload.get("source_scope") or []),
        }
    return enriched


def _should_stop_after_turn(read_model: AiSandboxRunReadModel) -> bool:
    return read_model.stop_reason in {
        AiSandboxStopReason.SAFETY_STOP,
        AiSandboxStopReason.PROVIDER_ERROR,
        AiSandboxStopReason.VALIDATION_REJECTED,
    }


def _exit_code_for(
    read_model: AiSandboxRunReadModel,
    *,
    smoke_failed: bool,
) -> int:
    if smoke_failed:
        return 1
    if read_model.stop_reason in {
        AiSandboxStopReason.SAFETY_STOP,
        AiSandboxStopReason.PROVIDER_ERROR,
        AiSandboxStopReason.VALIDATION_REJECTED,
    }:
        return 1
    return 0


def _summary_header(
    read_model: AiSandboxRunReadModel,
    *,
    artifacts: Sequence[_TurnArtifact],
) -> str:
    lines = [
        f"Turns: {len(artifacts)}",
        f"Stop reason: {read_model.stop_reason.value if read_model.stop_reason else None}",
        f"Can continue: {str(read_model.can_continue).lower()}",
        "Artifacts:",
    ]
    for artifact in artifacts:
        lines.append(f"- {artifact.spec.role}:{artifact.spec.actor_id or 'keeper'}")
        lines.append(f"  summary: {artifact.summary_path}")
        lines.append(f"  dry_run: {artifact.dry_run_path}")
    lines.append("")
    return "\n".join(lines)


def _markdown_with_artifacts(
    read_model: AiSandboxRunReadModel,
    *,
    artifacts: Sequence[_TurnArtifact],
) -> str:
    markdown = render_markdown_preview(read_model)
    lines = [markdown.rstrip(), "", "## Artifacts", ""]
    for artifact in artifacts:
        lines.append(f"- `{artifact.spec.role}:{artifact.spec.actor_id or 'keeper'}`")
        lines.append(f"- Summary JSON: `{artifact.summary_path}`")
        lines.append(f"- Dry-run JSON: `{artifact.dry_run_path}`")
    lines.append("")
    return "\n".join(lines)


def _read_model_payload(
    read_model: AiSandboxRunReadModel,
    *,
    artifacts: Sequence[_TurnArtifact],
) -> JsonObject:
    return {
        "session_id": read_model.session_id,
        "scenario_title": read_model.scenario_title,
        "mode": read_model.mode,
        "state_version": read_model.state_version,
        "can_continue": read_model.can_continue,
        "stop_reason": read_model.stop_reason.value if read_model.stop_reason else None,
        "generated_at": read_model.generated_at.isoformat(),
        "safety_flags": list(read_model.safety_flags),
        "rounds": [round_record.to_log_metadata() for round_record in read_model.rounds],
        "battle_report_lines": [
            line.to_payload() for line in read_model.battle_report_lines
        ],
        "artifacts": [
            {
                "role": artifact.spec.role,
                "actor_id": artifact.spec.actor_id,
                "summary_path": str(artifact.summary_path),
                "dry_run_path": str(artifact.dry_run_path),
                "summary_log_metadata": artifact.summary_metadata.get("summary_log_metadata"),
                "smoke_exit_code": artifact.smoke_exit_code,
            }
            for artifact in artifacts
        ],
    }


def _parse_json_output(text: str, *, field: str) -> JsonObject:
    stripped = text.strip()
    if not stripped:
        return _error_payload(
            code="sandbox_live_preview_empty_json_output",
            message="Expected JSON output from dev-only helper.",
            field=field,
        )
    try:
        payload = json.loads(stripped.splitlines()[-1])
    except json.JSONDecodeError:
        return _error_payload(
            code="sandbox_live_preview_invalid_json_output",
            message="Dev-only helper returned invalid JSON output.",
            field=field,
        )
    if not isinstance(payload, dict):
        return _error_payload(
            code="sandbox_live_preview_json_output_not_object",
            message="Dev-only helper JSON output must be an object.",
            field=field,
        )
    return payload


def _read_json_object(path: Path) -> JsonObject:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    return payload


def _turn_slug(spec: _TurnSpec) -> str:
    if spec.role == "keeper":
        return "keeper"
    actor = spec.actor_id or "unknown"
    safe_actor = "".join(
        char if char.isalnum() or char in {"-", "_"} else "-"
        for char in actor
    ).strip("-")
    return f"player-{safe_actor or 'unknown'}"


def _safe_error_details(payload: JsonObject) -> JsonObject:
    return {
        key: value
        for key, value in payload.items()
        if key
        in {
            "ok",
            "code",
            "message",
            "field",
            "session_id",
            "role",
            "actor_id",
        }
    }


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_json(stream: TextIO, payload: JsonObject) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


def _error_payload(
    *,
    code: str,
    message: str,
    field: str | None,
    details: JsonObject | None = None,
) -> JsonObject:
    payload: JsonObject = {
        "ok": False,
        "code": code,
        "message": message,
        "field": field,
        "mode": "read_model_only",
    }
    if details:
        payload["details"] = details
    return payload


if __name__ == "__main__":
    raise SystemExit(main())
