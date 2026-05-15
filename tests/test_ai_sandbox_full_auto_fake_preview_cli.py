from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from coc_runner.cli.ai_sandbox_full_auto_fake_preview import (
    run_ai_sandbox_full_auto_fake_preview,
)


REQUIRED_FLAGS = (
    "--sandbox-only-ack",
    "--non-authoritative-ack",
    "--drift-warning-ack",
    "--fake-model-only",
    "--no-provider",
    "--no-db-write",
    "--no-auto-approve",
    "--no-table-loop",
)


def _args(
    output_dir: Path | str,
    *,
    players: int = 3,
    rounds: int = 2,
    scripted_stop: str = "none",
    omit: set[str] | None = None,
) -> list[str]:
    omitted = omit or set()
    args = [
        "--sample",
        "fog-hotel-full-auto",
        "--players",
        str(players),
        "--rounds",
        str(rounds),
        "--scripted-stop",
        scripted_stop,
        "--output-dir",
        str(output_dir),
    ]
    args.extend(flag for flag in REQUIRED_FLAGS if flag not in omitted)
    return args


def _run_cli(
    output_dir: Path | str,
    *,
    players: int = 3,
    rounds: int = 2,
    scripted_stop: str = "none",
    omit: set[str] | None = None,
) -> tuple[int, dict[str, Any], str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_full_auto_fake_preview(
        _args(
            output_dir,
            players=players,
            rounds=rounds,
            scripted_stop=scripted_stop,
            omit=omit,
        ),
        stdout=stdout,
        stderr=stderr,
    )
    stdout_text = stdout.getvalue()
    stderr_text = stderr.getvalue()
    payload = json.loads(stdout_text) if stdout_text else {}
    return exit_code, payload, stdout_text, stderr_text


def _read_json(output_dir: Path) -> dict[str, Any]:
    return json.loads((output_dir / "full-auto-fake-run.json").read_text(encoding="utf-8"))


def _preview(output_dir: Path) -> str:
    return (output_dir / "full-auto-fake-preview.md").read_text(encoding="utf-8")


def _summary(output_dir: Path) -> str:
    return (output_dir / "full-auto-fake-run-summary.md").read_text(encoding="utf-8")


def _artifact_text(output_dir: Path) -> str:
    return "\n".join(
        (
            (output_dir / "full-auto-fake-run.json").read_text(encoding="utf-8"),
            _preview(output_dir),
            _summary(output_dir),
        )
    )


def _normalized_for_marker_scan(text: str) -> str:
    return (
        text.replace('"table_loop_used": false', '"allowed-table-loop-used": false')
        .replace('"no_table_loop": true', '"no-table-loop": true')
        .replace("no_auto_approve", "no-auto-approve")
    )


def test_cli_generates_artifacts_for_two_pl_one_round(tmp_path: Path) -> None:
    exit_code, payload, _, _ = _run_cli(tmp_path, players=2, rounds=1)

    assert exit_code == 0
    assert payload["ok"] is True
    assert (tmp_path / "full-auto-fake-run.json").is_file()
    assert (tmp_path / "full-auto-fake-preview.md").is_file()
    assert (tmp_path / "full-auto-fake-run-summary.md").is_file()


def test_cli_generates_artifacts_for_four_pl_two_rounds(tmp_path: Path) -> None:
    exit_code, _, _, _ = _run_cli(tmp_path, players=4, rounds=2)
    payload = _read_json(tmp_path)

    assert exit_code == 0
    assert payload["players"] == 4
    assert payload["rounds_completed"] == 2


def test_json_includes_fake_model_true(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)["fake_model"] is True


def test_json_includes_provider_called_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)["provider_called"] is False


def test_json_includes_db_written_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)["db_written"] is False


def test_json_includes_canonical_state_mutated_false(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)["canonical_state_mutated"] is False


def test_json_includes_not_authoritative_true(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)["not_authoritative"] is True


def test_json_includes_requires_human_review_for_handoff_true(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert _read_json(tmp_path)["requires_human_review_for_handoff"] is True


def test_markdown_includes_full_auto_fake_sandbox_preview(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert "Full-auto fake sandbox preview" in _preview(tmp_path)


def test_markdown_includes_ai_kp_plus_three_ai_pl(tmp_path: Path) -> None:
    _run_cli(tmp_path, players=3)

    assert "AI KP + 3 AI PL" in _preview(tmp_path)


def test_markdown_includes_no_db_write(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert "no DB write" in _preview(tmp_path)


def test_markdown_includes_no_provider(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert "no provider" in _preview(tmp_path)


def test_markdown_includes_no_auto_approve(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert "no auto approve" in _preview(tmp_path)


def test_markdown_includes_no_table_loop(tmp_path: Path) -> None:
    _run_cli(tmp_path)

    assert "no table-loop" in _preview(tmp_path)


def test_actor_order_is_kp_first_then_pls(tmp_path: Path) -> None:
    _run_cli(tmp_path, players=3)

    assert _read_json(tmp_path)["actor_order"] == [
        "keeper",
        "investigator-1",
        "investigator-2",
        "investigator-3",
    ]


def test_event_count_matches_rounds_times_actors(tmp_path: Path) -> None:
    _run_cli(tmp_path, players=3, rounds=2)

    assert _read_json(tmp_path)["timeline_event_count"] == 8


@pytest.mark.parametrize(
    ("scripted_stop", "expected"),
    (
        ("repeated_action_loop", "repeated_action_loop"),
        ("combat_or_san_required", "combat_or_san_required"),
        ("dice_required", "dice_required"),
        ("user_pause", "user_pause"),
    ),
)
def test_scripted_stop_works(
    tmp_path: Path,
    scripted_stop: str,
    expected: str,
) -> None:
    _run_cli(tmp_path, players=2, rounds=3, scripted_stop=scripted_stop)

    assert _read_json(tmp_path)["stop_reason"] == expected


def test_scripted_safety_stop_stops_before_later_actors(tmp_path: Path) -> None:
    _run_cli(tmp_path, players=4, rounds=3, scripted_stop="safety_stop")
    payload = _read_json(tmp_path)

    assert payload["stop_reason"] == "safety_stop"
    assert [output["actor_id"] for output in payload["actor_outputs"]] == [
        "keeper",
        "investigator-1",
    ]


@pytest.mark.parametrize(
    ("players", "rounds"),
    (
        (1, 1),
        (5, 1),
        (2, 0),
        (2, 6),
    ),
)
def test_rejects_invalid_players_or_rounds(
    tmp_path: Path,
    players: int,
    rounds: int,
) -> None:
    exit_code, _, _, stderr = _run_cli(tmp_path, players=players, rounds=rounds)

    assert exit_code == 2
    assert json.loads(stderr)["ok"] is False


@pytest.mark.parametrize(
    "missing_flag",
    (
        "--sandbox-only-ack",
        "--non-authoritative-ack",
        "--fake-model-only",
        "--no-provider",
        "--no-db-write",
        "--no-auto-approve",
        "--no-table-loop",
    ),
)
def test_rejects_missing_required_flags(
    tmp_path: Path,
    missing_flag: str,
) -> None:
    exit_code, _, _, stderr = _run_cli(tmp_path, omit={missing_flag})

    assert exit_code == 2
    assert json.loads(stderr)["ok"] is False


def test_rejects_output_traversal() -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = run_ai_sandbox_full_auto_fake_preview(
        _args("build-artifacts/../escape"),
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert json.loads(stderr.getvalue())["code"] == "unsafe_output_dir"


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "data/coc_runner.db",
    ),
)
def test_artifacts_exclude_forbidden_markers(tmp_path: Path, marker: str) -> None:
    _run_cli(tmp_path)

    assert marker.lower() not in _normalized_for_marker_scan(_artifact_text(tmp_path)).lower()


def test_artifacts_exclude_table_loop_marker_except_allowed_boundary_labels(
    tmp_path: Path,
) -> None:
    _run_cli(tmp_path)

    assert "table_loop" not in _normalized_for_marker_scan(_artifact_text(tmp_path)).lower()


def test_cli_source_has_no_runtime_or_authoritative_imports() -> None:
    source = Path("src/coc_runner/cli/ai_sandbox_full_auto_fake_preview.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    forbidden_import_fragments = (
        "SessionService",
        "repository",
        "review_service",
        "approve",
        "table_loop",
        "api.",
        "fastapi",
        "electron",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
        "local_provider",
    )
    for marker in forbidden_import_fragments:
        assert marker not in import_lines

