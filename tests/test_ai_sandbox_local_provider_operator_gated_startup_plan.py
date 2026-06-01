from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pytest

from scripts.build_local_provider_operator_gated_startup_plan import (
    OPERATOR_ACKS,
    run as run_startup_plan,
)


LOCALHOST_URL = "http://127.0.0.1:11434/api/generate"
START_COMMAND = (
    "operator-reviewed command placeholder --host 127.0.0.1 --port 11434"
)


class StartupPlanResult:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.json_path = Path(str(payload["json_path"]))
        self.markdown_path = Path(str(payload["markdown_path"]))
        self.html_path = Path(str(payload["html_path"]))
        self.plan_json = json.loads(self.json_path.read_text(encoding="utf-8"))
        self.markdown = self.markdown_path.read_text(encoding="utf-8")
        self.html = self.html_path.read_text(encoding="utf-8")


def test_missing_startup_command_skips(tmp_path: Path) -> None:
    result = _run_plan(tmp_path, base_url=LOCALHOST_URL, start_command=None)
    plan = _plan_json(result)

    assert result["code"] == 0
    assert plan["readiness_status"] == "not_ready_missing_startup_command"
    assert "operator-provided startup command" in plan["missing_requirements"]
    assert plan["process_started"] is False
    assert plan["provider_called"] is False


def test_missing_base_url_skips(tmp_path: Path) -> None:
    result = _run_plan(tmp_path, base_url=None, start_command=START_COMMAND)
    plan = _plan_json(result)

    assert result["code"] == 0
    assert plan["readiness_status"] == "not_ready_missing_endpoint"
    assert "operator-provided localhost endpoint" in plan["missing_requirements"]
    assert plan["process_started"] is False
    assert plan["provider_called"] is False


def test_missing_ack_skips(tmp_path: Path) -> None:
    result = _run_plan(
        tmp_path,
        base_url=LOCALHOST_URL,
        start_command=START_COMMAND,
        omit_ack="--operator-ack-model-safe",
    )
    plan = _plan_json(result)

    assert result["code"] == 0
    assert plan["readiness_status"] == "not_ready_missing_ack"
    assert "--operator-ack-model-safe" in plan["missing_requirements"]
    assert plan["process_started"] is False
    assert plan["provider_called"] is False


def test_unsupported_provider_preset_rejected(tmp_path: Path) -> None:
    result = _run_plan(
        tmp_path,
        provider_preset="haunted-provider",
        base_url=LOCALHOST_URL,
        start_command=START_COMMAND,
    )

    assert result["code"] == 2
    assert "unsupported_provider_preset" in result["stderr"]


def test_non_localhost_url_rejected(tmp_path: Path) -> None:
    result = _run_plan(
        tmp_path,
        base_url="https://example.com/v1/chat/completions",
        start_command=START_COMMAND,
    )

    assert result["code"] == 2
    assert "non_localhost_base_url" in result["stderr"]


def test_provided_startup_command_is_recorded_as_text_only(tmp_path: Path) -> None:
    result = _run_ready_plan(tmp_path)
    plan = result.plan_json

    assert plan["readiness_status"] == "operator_gated_ready_to_run_plan"
    assert plan["operator_start_command_provided"] is True
    assert plan["operator_start_command_text"] == START_COMMAND
    assert START_COMMAND in result.markdown
    assert START_COMMAND in result.html


def test_startup_command_is_not_executed(tmp_path: Path) -> None:
    sentinel = tmp_path / "should-not-exist.txt"
    command = f"Set-Content -LiteralPath {sentinel} -Value launched"

    result = _run_ready_plan(tmp_path, start_command=command)

    assert result.plan_json["startup_command_template"] == command
    assert result.plan_json["process_started"] is False
    assert result.plan_json["provider_called"] is False
    assert not sentinel.exists()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("process_started", False),
        ("provider_called", False),
        ("commands_are_copy_only", True),
        ("exec_bound", False),
        ("mutation_callback_bound", False),
        ("raw_provider_body_persisted", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_ready_plan_preserves_no_exec_and_safety_fields(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    result = _run_ready_plan(tmp_path)

    assert result.plan_json[field] == expected


def test_output_includes_manual_smoke_command_template(tmp_path: Path) -> None:
    result = _run_ready_plan(tmp_path, provider_preset="ollama-generate")
    command = result.plan_json["manual_smoke_command_template"]

    assert "scripts\\run_generated_provider_full_auto_real_provider_manual_smoke.py" in command
    assert f"--base-url {LOCALHOST_URL}" in command
    assert "--provider-preset ollama-generate" in command
    assert "--display-locale zh-CN" in command
    assert "--players 2" in command
    assert "--max-rounds 1" in command
    assert "--no-db-write" in command
    assert "--no-review-enqueue" in command
    assert "--no-canonical-mutation" in command
    assert "--no-table-loop" in command


def test_output_includes_no_go_conditions(tmp_path: Path) -> None:
    result = _run_ready_plan(tmp_path)
    no_go = result.plan_json["no_go_conditions"]

    assert "Do not guess endpoint" in no_go
    assert "Do not auto-start model" in no_go
    assert "Do not use non-localhost provider" in no_go
    assert "Do not persist raw provider body" in no_go
    assert "No port scanning" in no_go
    assert "No DB write" in no_go


def test_output_records_provider_shape_metadata(tmp_path: Path) -> None:
    result = _run_ready_plan(tmp_path, provider_preset="llama-cpp-completion")

    assert result.plan_json["provider_preset"] == "llama-cpp-completion"
    assert result.plan_json["provider_request_shape"] == "llama-cpp-completion.prompt"
    assert result.plan_json["provider_response_shape"] == (
        "llama-cpp-completion.content"
    )


def test_rejects_output_traversal() -> None:
    result = _run_plan(Path("..") / "unsafe")

    assert result["code"] == 2
    assert "output_traversal_forbidden" in result["stderr"]


def test_rejects_data_coc_runner_db_path(tmp_path: Path) -> None:
    result = _run_plan(tmp_path / "data" / "coc_runner.db")

    assert result["code"] == 2
    assert "production_db_path_forbidden" in result["stderr"]


def test_rejects_forbidden_marker_in_startup_command(tmp_path: Path) -> None:
    result = _run_plan(
        tmp_path,
        base_url=LOCALHOST_URL,
        start_command="safe prefix raw_context",
    )

    assert result["code"] == 2
    assert "forbidden_marker:raw_context" in result["stderr"]


def test_source_has_no_process_launch_usage() -> None:
    source = _startup_plan_source().casefold()

    for forbidden in (
        "subprocess",
        "popen",
        "start-process",
        "start-job",
        "start-service",
        "new-service",
        "os.system",
        ".start(",
    ):
        assert forbidden not in source


def test_source_has_no_provider_or_model_startup_code() -> None:
    source = _startup_plan_source().casefold()

    for forbidden in (
        "ollama serve",
        "llama-server",
        "llama.cpp --",
        "from fastapi",
        "import fastapi",
        "sqlite3.connect",
        "create_engine",
    ):
        assert forbidden not in source


def test_source_has_no_db_service_review_approve_table_loop_imports() -> None:
    import_lines = "\n".join(
        line for line in _startup_plan_source().splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "provider_runtime",
        "shim",
        "model_process",
        "db",
        "database",
        "review_service",
        "approve",
        "table_loop",
        "fastapi",
        "sqlite",
        "sqlalchemy",
    ):
        assert forbidden not in import_tokens


def _run_ready_plan(
    output_dir: Path,
    *,
    provider_preset: str = "openai-compatible-chat",
    start_command: str = START_COMMAND,
) -> StartupPlanResult:
    result = _run_plan(
        output_dir,
        provider_preset=provider_preset,
        base_url=LOCALHOST_URL,
        start_command=start_command,
    )
    assert result["code"] == 0, result["stderr"]
    return StartupPlanResult(json.loads(result["stdout"]))


def _plan_json(result: dict[str, str | int]) -> dict[str, object]:
    assert result["code"] == 0, result["stderr"]
    payload = json.loads(str(result["stdout"]))
    path = Path(str(payload["json_path"]))
    return json.loads(path.read_text(encoding="utf-8"))


def _run_plan(
    output_dir: Path,
    *,
    provider_preset: str = "openai-compatible-chat",
    base_url: str | None = None,
    start_command: str | None = None,
    omit_ack: str | None = None,
) -> dict[str, str | int]:
    args = [
        "--output-dir",
        str(output_dir),
        "--provider-preset",
        provider_preset,
    ]
    if base_url is not None:
        args.extend(("--base-url", base_url))
    if start_command is not None:
        args.extend(("--operator-provided-start-command", start_command))
    for flag in OPERATOR_ACKS.values():
        if flag != omit_ack:
            args.append(flag)

    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_startup_plan(args, stdout=stdout, stderr=stderr)
    return {
        "code": code,
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
    }


def _startup_plan_source() -> str:
    return Path("scripts/build_local_provider_operator_gated_startup_plan.py").read_text(
        encoding="utf-8"
    )
