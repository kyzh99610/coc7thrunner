from __future__ import annotations

import io
import json
from pathlib import Path

from coc_runner.cli import ai_sandbox_shadow_preview
from coc_runner.cli.ai_sandbox_shadow_preview import run_ai_sandbox_shadow_preview


def _run(
    tmp_path: Path,
    *args: str,
) -> tuple[int, str, str, Path, Path]:
    output_md = tmp_path / "shadow-preview.md"
    output_json = tmp_path / "shadow-preview-read-model.json"
    argv = [
        "--sample",
        "fog-hotel-shadow",
        "--rounds",
        "2",
        "--players",
        "2",
        "--output-md",
        str(output_md),
        "--output-json",
        str(output_json),
    ]
    if args:
        argv = list(args)
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_shadow_preview(
        argv,
        stdout=stdout,
        stderr=stderr,
    )
    return exit_code, stdout.getvalue(), stderr.getvalue(), output_md, output_json


def _payload(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def test_sample_cli_writes_markdown_and_json_artifacts(tmp_path: Path) -> None:
    exit_code, stdout, stderr, output_md, output_json = _run(tmp_path)

    assert exit_code == 0
    assert stderr == ""
    assert output_md.exists()
    assert output_json.exists()
    assert "multi_round_shadow_preview" in stdout


def test_markdown_contains_shadow_synthetic_memory_and_safety_copy(tmp_path: Path) -> None:
    _, _, _, output_md, _ = _run(tmp_path)

    markdown = output_md.read_text(encoding="utf-8")
    assert "Shadow preview only" in markdown
    assert "Synthetic memory" in markdown
    assert "Not authoritative" in markdown
    assert "No DB write" in markdown
    assert "No auto approve" in markdown
    assert "未写入权威状态" in markdown


def test_markdown_groups_multiple_rounds(tmp_path: Path) -> None:
    _, _, _, output_md, _ = _run(tmp_path)

    markdown = output_md.read_text(encoding="utf-8")
    assert "### Shadow Round 1" in markdown
    assert "### Shadow Round 2" in markdown


def test_json_output_has_max_rounds_reached_for_normal_sample(tmp_path: Path) -> None:
    _, _, _, _, output_json = _run(tmp_path)

    payload = _payload(output_json)
    assert payload["stop_reason"] == "max_rounds_reached"


def test_json_output_has_canonical_state_mutated_false(tmp_path: Path) -> None:
    _, _, _, _, output_json = _run(tmp_path)

    payload = _payload(output_json)
    assert payload["metadata"]["canonical_state_mutated"] is False


def test_rounds_zero_rejected(tmp_path: Path) -> None:
    exit_code, _, stderr, output_md, output_json = _run(
        tmp_path,
        "--sample",
        "fog-hotel-shadow",
        "--rounds",
        "0",
        "--players",
        "2",
        "--output-md",
        str(tmp_path / "out.md"),
        "--output-json",
        str(tmp_path / "out.json"),
    )

    assert exit_code == 2
    assert "invalid_rounds" in stderr
    assert not output_md.exists()
    assert not output_json.exists()


def test_rounds_above_five_rejected(tmp_path: Path) -> None:
    exit_code, _, stderr, _, _ = _run(
        tmp_path,
        "--sample",
        "fog-hotel-shadow",
        "--rounds",
        "6",
        "--players",
        "2",
        "--output-md",
        str(tmp_path / "out.md"),
        "--output-json",
        str(tmp_path / "out.json"),
    )

    assert exit_code == 2
    assert "invalid_rounds" in stderr


def test_players_zero_rejected(tmp_path: Path) -> None:
    exit_code, _, stderr, _, _ = _run(
        tmp_path,
        "--sample",
        "fog-hotel-shadow",
        "--rounds",
        "2",
        "--players",
        "0",
        "--output-md",
        str(tmp_path / "out.md"),
        "--output-json",
        str(tmp_path / "out.json"),
    )

    assert exit_code == 2
    assert "invalid_players" in stderr


def test_players_above_four_rejected(tmp_path: Path) -> None:
    exit_code, _, stderr, _, _ = _run(
        tmp_path,
        "--sample",
        "fog-hotel-shadow",
        "--rounds",
        "2",
        "--players",
        "5",
        "--output-md",
        str(tmp_path / "out.md"),
        "--output-json",
        str(tmp_path / "out.json"),
    )

    assert exit_code == 2
    assert "invalid_players" in stderr


def test_output_has_no_raw_context_model_or_provider_markers(tmp_path: Path) -> None:
    _, _, _, output_md, output_json = _run(tmp_path)
    combined = output_md.read_text(encoding="utf-8") + output_json.read_text(encoding="utf-8")

    assert "raw_context" not in combined
    assert "raw_model_output" not in combined
    assert "raw_provider_envelope" not in combined


def test_output_has_no_secret_markers(tmp_path: Path) -> None:
    _, _, _, output_md, output_json = _run(tmp_path)
    combined = output_md.read_text(encoding="utf-8") + output_json.read_text(encoding="utf-8")

    assert "secret_state_refs" not in combined
    assert "private_notes" not in combined
    assert "AI_PLAYER_SECRET_MARKER" not in combined


def test_output_has_no_direct_mutation_marker_except_no_auto_approve_copy(
    tmp_path: Path,
) -> None:
    _, _, _, output_md, output_json = _run(tmp_path)
    combined = output_md.read_text(encoding="utf-8") + output_json.read_text(encoding="utf-8")
    normalized = combined.replace("No auto approve", "")

    assert "execute_directly" not in normalized
    assert "mutate_state" not in normalized
    assert "auto_approve" not in normalized
    assert "auto approve" not in normalized.lower()


def test_malicious_input_text_is_escaped_in_markdown(tmp_path: Path) -> None:
    input_path = tmp_path / "shadow-input.json"
    output_md = tmp_path / "shadow.md"
    output_json = tmp_path / "shadow.json"
    input_path.write_text(
        json.dumps(
            {
                "memory_entries": [
                    {
                        "entry_id": "evil",
                        "round_index": 1,
                        "actor_id": "ai-investigator-1",
                        "role": "player",
                        "summary": "<script>alert(1)</script>",
                        "action_label": "<b>act</b>",
                        "visibility": "public",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    exit_code, _, stderr, _, _ = _run(
        tmp_path,
        "--input",
        str(input_path),
        "--rounds",
        "1",
        "--players",
        "1",
        "--output-md",
        str(output_md),
        "--output-json",
        str(output_json),
    )

    markdown = output_md.read_text(encoding="utf-8")
    assert exit_code == 0
    assert stderr == ""
    assert "<script>alert(1)</script>" not in markdown
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in markdown


def test_unsafe_input_safety_stops_without_printing_raw_marker(tmp_path: Path) -> None:
    input_path = tmp_path / "shadow-input.json"
    output_md = tmp_path / "shadow.md"
    output_json = tmp_path / "shadow.json"
    input_path.write_text(
        json.dumps(
            {
                "memory_entries": [
                    {
                        "entry_id": "evil",
                        "round_index": 1,
                        "actor_id": "ai-investigator-1",
                        "role": "player",
                        "summary": "raw_context execute_directly mutate_state",
                        "visibility": "public",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    exit_code, _, _, _, _ = _run(
        tmp_path,
        "--input",
        str(input_path),
        "--rounds",
        "1",
        "--players",
        "1",
        "--output-md",
        str(output_md),
        "--output-json",
        str(output_json),
    )

    combined = output_md.read_text(encoding="utf-8") + output_json.read_text(encoding="utf-8")
    assert exit_code == 0
    assert "safety_stop" in combined
    assert "raw_context" not in combined
    assert "execute_directly" not in combined
    assert "mutate_state" not in combined


def test_cli_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_shadow_preview.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_cli_has_no_provider_shim_or_model_runtime_import() -> None:
    source = Path(ai_sandbox_shadow_preview.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_shadow_preview.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
