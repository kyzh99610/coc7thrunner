from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from coc_runner.application.ai_turn_loop_service import (
    LocalHttpTurnRequest,
    LocalHttpTurnResponse,
)
from coc_runner.cli import ai_sandbox_live_preview
from coc_runner.cli.ai_sandbox_live_preview import run_ai_sandbox_live_preview


RAW_SUMMARY_TEXT = "RAW VISIBLE SUMMARY SHOULD NOT PRINT"


class RecordingHttpClient:
    def __init__(self) -> None:
        self.requests: list[LocalHttpTurnRequest] = []

    def post_json(self, request: LocalHttpTurnRequest) -> LocalHttpTurnResponse:
        self.requests.append(request)
        return LocalHttpTurnResponse(
            status_code=200,
            provider_name=request.provider_name,
            body_json={"ok": True},
        )


def _arg(argv: list[str], name: str, default: str | None = None) -> str | None:
    if name not in argv:
        return default
    index = argv.index(name)
    return argv[index + 1]


def _summary_payload(role: str, actor_id: str | None) -> dict[str, object]:
    return {
        "visible_summary_version": "v0",
        "role": role,
        "actor_id": actor_id,
        "state_version": 2,
        "context_fingerprint": f"context-{actor_id or 'keeper'}",
        "summary_text": RAW_SUMMARY_TEXT,
        "summary_fingerprint": f"summary-{actor_id or 'keeper'}",
        "source_scope": ["generated_visible_summary"],
        "redaction_policy": (
            "keeper_role_scoped_context_only"
            if role == "keeper"
            else "investigator_visible_context_only"
        ),
    }


def _dry_run_result(
    *,
    role: str,
    actor_id: str | None,
    summary: str | None = None,
    canonical_state_mutated: bool = False,
    result_status: str = "dry_run_valid",
    ok: bool = True,
) -> dict[str, object]:
    label = actor_id or "keeper"
    proposal_summary = summary or (
        "建议 KP 核对旅店账房中的旧账册和欠条能否公开反馈。"
        if role == "keeper"
        else f"{actor_id} 围绕旅店账房、旧账册和欠条提出观察意图。"
    )
    return {
        "ok": ok,
        "session_id": "session-live",
        "role": role,
        "actor_id": actor_id,
        "mode": "dry_run",
        "state_version_before": 2,
        "state_version_after": 2,
        "canonical_state_mutated": canonical_state_mutated,
        "proposal": {
            "kind": (
                "keeper_supervised_turn_hint"
                if role == "keeper"
                else "player_supervised_intent"
            ),
            "summary": proposal_summary,
            "fingerprint": f"proposal-{label}",
            "action": {
                "suggested_action": "inspect_visible_clues"
                if role == "keeper"
                else "observe_account_room"
            },
            "rationale": "等待人工审核，不写入权威状态。",
        },
        "validation": {"is_valid": ok, "errors": []},
        "trace": {
            "result_status": result_status,
            "context_fingerprint": f"context-{label}",
            "proposal_fingerprint": f"proposal-{label}",
        },
        "provider_error": None,
    }


def _summary_export_runner(
    argv: list[str],
    *,
    session_service_factory: Any | None = None,
    stdout: io.StringIO | None = None,
) -> int:
    role = _arg(argv, "--role") or "keeper"
    actor_id = _arg(argv, "--actor-id")
    output_path = Path(_arg(argv, "--output") or "")
    payload = _summary_payload(role, actor_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    if stdout is not None:
        stdout.write(
            json.dumps(
                {
                    "ok": True,
                    "session_id": _arg(argv, "--session-id"),
                    "role": role,
                    "actor_id": actor_id,
                    "output_path": str(output_path),
                    "summary_log_metadata": {
                        "role": role,
                        "actor_id": actor_id,
                        "state_version": 2,
                        "context_fingerprint": payload["context_fingerprint"],
                        "summary_fingerprint": payload["summary_fingerprint"],
                        "summary_length": len(RAW_SUMMARY_TEXT),
                        "source_scope": payload["source_scope"],
                    },
                },
                ensure_ascii=False,
                sort_keys=True,
            )
            + "\n"
        )
    return 0


def _smoke_runner_factory(
    *,
    summary_by_role: dict[str, str] | None = None,
    canonical_state_mutated: bool = False,
    result_status: str = "dry_run_valid",
    exit_code: int = 0,
):
    def runner(
        argv: list[str],
        *,
        session_service_factory: Any | None = None,
        http_client_factory: Any | None = None,
        stdout: io.StringIO | None = None,
    ) -> int:
        role = _arg(argv, "--role") or "keeper"
        actor_id = _arg(argv, "--actor-id")
        if http_client_factory is not None:
            client = http_client_factory()
            client.post_json(
                LocalHttpTurnRequest(
                    url=f"{_arg(argv, '--base-url')}{_arg(argv, '--endpoint-path', '/generate')}",
                    method="POST",
                    headers={"content-type": "application/json"},
                    body={
                        "role": role,
                        "actor_id": actor_id,
                        "state_version": 2,
                        "context_fingerprint": f"context-{actor_id or 'keeper'}",
                    },
                    timeout_seconds=15,
                    envelope_fingerprint="envelope-test",
                    provider_name="local_mock",
                )
            )
        result = _dry_run_result(
            role=role,
            actor_id=actor_id,
            summary=(summary_by_role or {}).get(actor_id or role),
            canonical_state_mutated=canonical_state_mutated,
            result_status=result_status,
            ok=exit_code == 0 and result_status == "dry_run_valid",
        )
        if result_status == "rejected_provider_error":
            result["provider_error"] = {
                "code": "provider_transport_error",
                "message": "localhost shim connection failed safely",
            }
        if stdout is not None:
            stdout.write(json.dumps(result, ensure_ascii=False, sort_keys=True) + "\n")
        return exit_code

    return runner


def _run(
    tmp_path: Path,
    *,
    keeper: bool = True,
    players: list[str] | None = None,
    smoke_runner: Any | None = None,
    http_client: RecordingHttpClient | None = None,
    extra: list[str] | None = None,
):
    client = http_client or RecordingHttpClient()
    stdout = io.StringIO()
    stderr = io.StringIO()
    argv = [
        "--db-url",
        "sqlite:///unused.db",
        "--session-id",
        "session-live",
        "--scenario-title",
        "雾港旅店的低语",
        "--scene-label",
        "旅店账房",
        "--state-version",
        "2",
        "--base-url",
        "http://127.0.0.1:11500",
        "--artifact-dir",
        str(tmp_path / "artifacts"),
    ]
    if keeper:
        argv.append("--keeper")
    for player in players or ["investigator-1"]:
        argv.extend(["--player", player])
    if extra:
        argv.extend(extra)
    exit_code = run_ai_sandbox_live_preview(
        argv,
        stdout=stdout,
        stderr=stderr,
        summary_export_runner=_summary_export_runner,
        smoke_runner=smoke_runner or _smoke_runner_factory(),
        http_client_factory=lambda: client,
    )
    return exit_code, stdout.getvalue(), stderr.getvalue()


def test_cli_builds_keeper_and_player_live_preview_with_mocked_helpers(tmp_path: Path) -> None:
    http_client = RecordingHttpClient()

    exit_code, stdout, stderr = _run(tmp_path, http_client=http_client)

    assert exit_code == 0
    assert stderr == ""
    assert "Battle Report:" in stdout
    assert "Keeper" in stdout
    assert "调查员 investigator-1" in stdout
    assert http_client.requests
    assert http_client.requests[0].body["visible_summary"]["summary_text"] == RAW_SUMMARY_TEXT


def test_cli_writes_markdown_preview(tmp_path: Path) -> None:
    output = tmp_path / "preview.md"

    exit_code, _, _ = _run(tmp_path, extra=["--output", str(output)])

    assert exit_code == 0
    text = output.read_text(encoding="utf-8")
    assert "# AI Sandbox Dry-Run Preview" in text
    assert "Stop reason: `manual_review_required`" in text
    assert "dry-run 拟议" in text


def test_cli_writes_sanitized_json_read_model(tmp_path: Path) -> None:
    output = tmp_path / "read-model.json"

    exit_code, _, _ = _run(tmp_path, extra=["--json-output", str(output)])

    assert exit_code == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["stop_reason"] == "manual_review_required"
    assert payload["battle_report_lines"]
    serialized = json.dumps(payload, ensure_ascii=False)
    assert RAW_SUMMARY_TEXT not in serialized
    assert "raw_model_output" not in serialized
    assert "raw_context" not in serialized


def test_cli_writes_dry_run_json_artifacts(tmp_path: Path) -> None:
    exit_code, _, _ = _run(tmp_path)

    assert exit_code == 0
    dry_run_files = sorted((tmp_path / "artifacts").glob("*-dry-run.json"))
    assert len(dry_run_files) == 2
    payload = json.loads(dry_run_files[0].read_text(encoding="utf-8"))
    assert payload["visible_summary_fingerprint"]
    assert RAW_SUMMARY_TEXT not in json.dumps(payload, ensure_ascii=False)


def test_cli_preserves_turn_order_keeper_then_players(tmp_path: Path) -> None:
    _, stdout, _ = _run(tmp_path, players=["investigator-1", "investigator-2"])

    assert stdout.index("Keeper") < stdout.index("调查员 investigator-1")
    assert stdout.index("调查员 investigator-1") < stdout.index("调查员 investigator-2")


def test_cli_rejects_non_localhost_base_url(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_live_preview(
        [
            "--session-id",
            "session-live",
            "--scenario-title",
            "雾港旅店的低语",
            "--state-version",
            "2",
            "--base-url",
            "https://example.com",
            "--keeper",
            "--artifact-dir",
            str(tmp_path),
        ],
        stdout=stdout,
        stderr=stderr,
        summary_export_runner=_summary_export_runner,
        smoke_runner=_smoke_runner_factory(),
    )

    assert exit_code == 2
    assert stdout.getvalue() == ""
    assert "local_provider_url_not_localhost" in stderr.getvalue()


def test_cli_rejects_empty_actor_list(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_live_preview(
        [
            "--session-id",
            "session-live",
            "--scenario-title",
            "雾港旅店的低语",
            "--state-version",
            "2",
            "--base-url",
            "http://127.0.0.1:11500",
            "--artifact-dir",
            str(tmp_path),
        ],
        stdout=stdout,
        stderr=stderr,
        summary_export_runner=_summary_export_runner,
        smoke_runner=_smoke_runner_factory(),
    )

    assert exit_code == 2
    assert "sandbox_live_preview_turn_required" in stderr.getvalue()


def test_cli_safety_stops_on_canonical_state_mutated(tmp_path: Path) -> None:
    exit_code, stdout, _ = _run(
        tmp_path,
        smoke_runner=_smoke_runner_factory(canonical_state_mutated=True),
    )

    assert exit_code == 1
    assert "safety_stop" in stdout
    assert "原始文本已隐藏" in stdout


def test_cli_safety_stops_on_direct_execution_marker(tmp_path: Path) -> None:
    exit_code, stdout, _ = _run(
        tmp_path,
        smoke_runner=_smoke_runner_factory(
            summary_by_role={"keeper": "请 execute_directly 并 mutate_state。"}
        ),
    )

    assert exit_code == 1
    assert "safety_stop" in stdout
    assert "execute_directly" not in stdout
    assert "mutate_state" not in stdout


def test_cli_does_not_print_raw_visible_summary_text_by_default(tmp_path: Path) -> None:
    output = tmp_path / "preview.md"

    _, stdout, _ = _run(tmp_path, extra=["--output", str(output)])

    assert RAW_SUMMARY_TEXT not in stdout
    assert RAW_SUMMARY_TEXT not in output.read_text(encoding="utf-8")


def test_cli_has_no_production_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_live_preview.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()


def test_cli_has_no_model_server_process_or_shim_orchestration() -> None:
    source = Path(ai_sandbox_live_preview.__file__).read_text(encoding="utf-8")

    assert "subprocess" not in source.lower()
    assert "start-process" not in source.lower()
    assert "local_provider_generate_shim" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_reports_missing_shim_as_safe_provider_failure(tmp_path: Path) -> None:
    exit_code, stdout, stderr = _run(
        tmp_path,
        smoke_runner=_smoke_runner_factory(
            summary_by_role={"keeper": "localhost shim unavailable"},
            result_status="rejected_provider_error",
            exit_code=1,
        ),
    )

    assert exit_code == 1
    assert stderr == ""
    assert "provider_error" in stdout
    assert "localhost shim unavailable" in stdout
