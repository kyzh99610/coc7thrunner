from __future__ import annotations

import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from coc_runner.application.ai_sandbox_bounded_demo_prompt_selection import (
    BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256,
)
from coc_runner.application.ai_sandbox_bounded_demo_request_preparation import (
    DEFAULT_BOUNDED_DEMO_INVESTIGATOR_DECLARATION,
)
from coc_runner.cli import ai_sandbox_bounded_demo_dry_run as cli


ROOT = Path(__file__).resolve().parents[1]
MODULE = "coc_runner.cli.ai_sandbox_bounded_demo_dry_run"
BASELINE_PROMPT = (
    ROOT
    / "src"
    / "coc_runner"
    / "prompts"
    / "local_llm"
    / "bounded_demo_investigator_response_user_prompt.txt"
)


def _run(*args: str) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = cli.run_bounded_demo_dry_run(
        list(args),
        stdout=stdout,
        stderr=stderr,
    )
    return exit_code, stdout.getvalue(), stderr.getvalue()


def _json(*args: str) -> dict[str, object]:
    exit_code, stdout, stderr = _run(*args, "--json")
    assert exit_code == 0
    assert stderr == ""
    payload = json.loads(stdout)
    assert isinstance(payload, dict)
    return payload


def _subprocess(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    current_pythonpath = env.get("PYTHONPATH", "")
    src_path = str(ROOT / "src")
    env["PYTHONPATH"] = (
        src_path
        if not current_pythonpath
        else os.pathsep.join((src_path, current_pythonpath))
    )
    return subprocess.run(
        [sys.executable, "-m", MODULE, *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=20,
    )


def test_import_is_side_effect_free(capsys: pytest.CaptureFixture[str]) -> None:
    importlib.reload(cli)

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_default_json_is_guardrailed_safe_metadata_only() -> None:
    payload = _json()

    assert payload == {
        "boundary_requirements": {
            "ai_draft": True,
            "keeper_review": True,
            "noncanonical": True,
        },
        "command": "bounded_demo_dry_run",
        "dev_only": True,
        "endpoint_class": "localhost_ollama",
        "fixture": "original-demo",
        "mode": "dry_run",
        "model": "qwen2.5:1.5b",
        "preparation_network_call_performed": False,
        "production_runtime": False,
        "prompt_file": (
            "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
        ),
        "prompt_sha256": payload["prompt_sha256"],
        "provider_budget_consumed": 0,
        "provider_call_performed": False,
        "rendered_prompt_displayed": False,
        "rendered_prompt_persisted": False,
        "scenario_title": "雾港钟声",
        "selected_variant": "guardrailed",
        "stream": False,
        "transport_invocation_performed": False,
    }
    assert len(str(payload["prompt_sha256"])) == 64
    assert "prompt" not in payload
    assert "payload" not in payload
    assert "endpoint" not in payload


def test_explicit_guardrailed_and_baseline_are_supported() -> None:
    guardrailed = _json("--variant", "guardrailed")
    baseline = _json("--variant", "baseline")

    assert guardrailed["selected_variant"] == "guardrailed"
    assert baseline["selected_variant"] == "baseline"
    assert baseline["prompt_file"] == (
        "bounded_demo_investigator_response_user_prompt.txt"
    )
    assert guardrailed["prompt_sha256"] != baseline["prompt_sha256"]
    assert guardrailed["boundary_requirements"] == {
        "ai_draft": True,
        "keeper_review": True,
        "noncanonical": True,
    }
    assert baseline["boundary_requirements"] == {
        "ai_draft": False,
        "keeper_review": False,
        "noncanonical": False,
    }


def test_baseline_template_hash_remains_unchanged() -> None:
    assert hashlib.sha256(BASELINE_PROMPT.read_bytes()).hexdigest() == (
        BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256
    )


def test_human_output_is_readable_and_safe() -> None:
    exit_code, stdout, stderr = _run()

    assert exit_code == 0
    assert stderr == ""
    for copy in (
        "Dev-only bounded demo dry-run",
        "模式：仅准备检查（network-free）",
        "Variant: guardrailed",
        "Prompt file:",
        "Prompt SHA-256:",
        "provider_call_performed=false",
        "provider_budget_consumed=0",
        "production_runtime=false",
    ):
        assert copy in stdout


def test_custom_safe_model_and_scenario_are_metadata_only() -> None:
    payload = _json(
        "--model",
        "qwen2.5:1.5b",
        "--scenario",
        "雾港钟声",
        "--fixture",
        "original-demo",
    )

    assert payload["model"] == "qwen2.5:1.5b"
    assert payload["scenario_title"] == "雾港钟声"
    assert payload["fixture"] == "original-demo"


def test_outputs_never_include_rendered_prompt_context_or_declaration() -> None:
    for args in ((), ("--json",), ("--variant", "baseline", "--json")):
        exit_code, stdout, stderr = _run(*args)
        serialized = stdout + stderr

        assert exit_code == 0
        assert cli._FIXED_SANITIZED_PRIOR_CONTEXT not in serialized
        assert DEFAULT_BOUNDED_DEMO_INVESTIGATOR_DECLARATION not in serialized
        assert "本次公开安全输入" not in serialized
        assert '"prompt":' not in serialized
        assert "raw_provider_envelope" not in serialized
        assert "raw_model_output" not in serialized
        assert "provider response" not in serialized.casefold()


@pytest.mark.parametrize(
    "args",
    [
        ("--variant", "unsupported"),
        ("--fixture", "unknown"),
        ("--output", "report.json"),
        ("--endpoint", "secret-value"),
        ("--url", "secret-value"),
        ("--network-authorized",),
        ("--execute",),
        ("--run-provider",),
    ],
)
def test_invalid_or_forbidden_options_fail_closed_without_echoing_values(
    args: tuple[str, ...],
) -> None:
    exit_code, stdout, stderr = _run(*args)

    assert exit_code == 2
    assert stdout == ""
    assert "bounded_demo_dry_run_invalid_arguments" in stderr
    assert "secret-value" not in stderr
    assert "Traceback" not in stderr


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (FileNotFoundError("private/path/prompt.txt"), "prompt_missing"),
        (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid"), "invalid_utf8"),
        (ValueError("sensitive preparation input"), "preparation_failed"),
    ],
)
def test_preparation_errors_are_concise_and_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    code: str,
) -> None:
    def fail_preparation(**_: object) -> object:
        raise error

    monkeypatch.setattr(
        cli,
        "prepare_bounded_demo_investigator_request",
        fail_preparation,
    )

    exit_code, stdout, stderr = _run("--json")

    assert exit_code == 2
    assert stdout == ""
    assert code in stderr
    assert "private/path" not in stderr
    assert "sensitive preparation input" not in stderr
    assert "Traceback" not in stderr


def test_direct_main_returns_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()
    monkeypatch.setattr(cli.sys, "stdout", stdout)
    monkeypatch.setattr(cli.sys, "stderr", stderr)

    assert cli.main(["--json"]) == 0
    assert json.loads(stdout.getvalue())["selected_variant"] == "guardrailed"
    assert stderr.getvalue() == ""


def test_python_module_entrypoint_succeeds_for_json_and_human_output() -> None:
    json_result = _subprocess("--json")
    human_result = _subprocess()

    assert json_result.returncode == 0
    assert json_result.stderr == ""
    assert json.loads(json_result.stdout)["selected_variant"] == "guardrailed"
    assert human_result.returncode == 0
    assert "Dev-only bounded demo dry-run" in human_result.stdout
    assert human_result.stderr == ""


def test_python_module_entrypoint_rejects_invalid_inputs_without_traceback() -> None:
    invalid_variant = _subprocess("--variant", "invalid")
    unknown_fixture = _subprocess("--fixture", "missing")

    assert invalid_variant.returncode != 0
    assert unknown_fixture.returncode != 0
    assert invalid_variant.stdout == ""
    assert unknown_fixture.stdout == ""
    assert "Traceback" not in invalid_variant.stderr
    assert "Traceback" not in unknown_fixture.stderr


def test_json_serialization_is_deterministic() -> None:
    first = _run("--json")
    second = _run("--json")

    assert first == second


def test_parser_exposes_only_safe_dry_run_options() -> None:
    option_strings = {
        option
        for action in cli.build_parser()._actions  # noqa: SLF001
        for option in action.option_strings
    }

    assert option_strings == {
        "-h",
        "--help",
        "--variant",
        "--model",
        "--scenario",
        "--fixture",
        "--json",
    }


def test_source_has_no_execution_transport_network_or_persistence_path() -> None:
    source = Path(cli.__file__).read_text(encoding="utf-8")
    forbidden_imports = (
        "ai_sandbox_bounded_demo_single_shot_execution",
        "AiSandboxActualHttpTransport",
        "urllib",
        "httpx",
        "requests",
        "socket",
        "subprocess",
        "Popen",
        "sqlite",
        "SessionService",
        "ReviewRepository",
        "table_loop",
    )
    forbidden_flags = (
        "--execute",
        "--run-provider",
        "--network-authorized",
        "--endpoint",
        "--url",
        "--output",
        "--context",
        "--prompt",
    )

    assert all(marker not in source for marker in forbidden_imports)
    assert all(flag not in source for flag in forbidden_flags)
    assert "prepare_bounded_demo_investigator_request" in source
    assert "get_bounded_demo_investigator_prompt_variant" in source
    assert "provider_budget_consumed\": 0" in source
