from __future__ import annotations

import io
import json
from pathlib import Path

from coc_runner.cli import ai_sandbox_selection_preview
from coc_runner.cli.ai_sandbox_selection_preview import run_ai_sandbox_selection_preview


HIDDEN_SENTINEL = "KP_ONLY_HIDDEN_LEDGER_TRUTH"


def _run(
    tmp_path: Path,
    *args: str,
) -> tuple[int, str, str, Path, Path]:
    output_json = tmp_path / "selection-preview.json"
    output_md = tmp_path / "selection-preview.md"
    stdout = io.StringIO()
    stderr = io.StringIO()
    argv = [
        "--sample",
        "fog-hotel",
        "--investigators",
        "2",
        "--seed",
        "42",
        "--output-json",
        str(output_json),
        "--output-md",
        str(output_md),
    ]
    if args:
        argv = list(args)
    exit_code = run_ai_sandbox_selection_preview(
        argv,
        stdout=stdout,
        stderr=stderr,
    )
    return exit_code, stdout.getvalue(), stderr.getvalue(), output_json, output_md


def _payload(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def _sample_payload(tmp_path: Path, *, count: int = 2, seed: str = "42") -> dict[str, object]:
    output_json = tmp_path / f"selection-{count}-{seed}.json"
    output_md = tmp_path / f"selection-{count}-{seed}.md"
    exit_code = run_ai_sandbox_selection_preview(
        [
            "--sample",
            "fog-hotel",
            "--investigators",
            str(count),
            "--seed",
            seed,
            "--output-json",
            str(output_json),
            "--output-md",
            str(output_md),
        ],
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert exit_code == 0
    return _payload(output_json)


def test_sample_mode_creates_json_and_markdown_artifacts(tmp_path: Path) -> None:
    exit_code, stdout, stderr, output_json, output_md = _run(tmp_path)

    assert exit_code == 0
    assert stderr == ""
    assert output_json.exists()
    assert output_md.exists()
    assert "artifact_only_selection_preview" in stdout


def test_output_says_artifact_only_not_canonical_no_db_no_auto_approve(
    tmp_path: Path,
) -> None:
    _, _, _, output_json, output_md = _run(tmp_path)
    payload = _payload(output_json)
    markdown = output_md.read_text(encoding="utf-8")

    assert payload["boundaries"]["artifact_only"] is True
    assert payload["boundaries"]["not_canonical_actors"] is True
    assert payload["boundaries"]["no_db_write"] is True
    assert payload["boundaries"]["no_auto_approve"] is True
    assert "Artifact-only preview" in markdown
    assert "Not canonical actors" in markdown
    assert "No DB write" in markdown
    assert "No auto approve" in markdown


def test_json_output_includes_scenario_public_preview(tmp_path: Path) -> None:
    _, _, _, output_json, _ = _run(tmp_path)
    payload = _payload(output_json)

    assert "调查员来到雾港旅店" in payload["scenario"]["player_preview"]["public_premise"]


def test_json_output_excludes_kp_only_premise_from_public_preview(tmp_path: Path) -> None:
    _, _, _, output_json, _ = _run(tmp_path)
    public_preview = _payload(output_json)["scenario"]["player_preview"]
    serialized = json.dumps(public_preview, ensure_ascii=False)

    assert "kp_only_premise" not in serialized
    assert "秘密线索" not in serialized


def test_json_output_excludes_hidden_facts_from_public_preview(tmp_path: Path) -> None:
    _, _, _, output_json, _ = _run(tmp_path)
    public_preview = _payload(output_json)["scenario"]["player_preview"]
    serialized = json.dumps(public_preview, ensure_ascii=False)

    assert "initial_hidden_facts" not in serialized
    assert HIDDEN_SENTINEL not in serialized


def test_markdown_public_section_excludes_hidden_sentinel(tmp_path: Path) -> None:
    _, _, _, _, output_md = _run(tmp_path)
    markdown = output_md.read_text(encoding="utf-8")
    public_section = markdown.split("## Keeper-Only Preview", maxsplit=1)[0]

    assert HIDDEN_SENTINEL not in public_section


def test_keeper_section_may_include_kp_only_preview_but_is_labeled(tmp_path: Path) -> None:
    _, _, _, _, output_md = _run(tmp_path)
    markdown = output_md.read_text(encoding="utf-8")

    assert "## Keeper-Only Preview" in markdown
    assert HIDDEN_SENTINEL in markdown
    assert "<summary>Keeper-only scenario notes</summary>" in markdown


def test_party_count_one_works(tmp_path: Path) -> None:
    payload = _sample_payload(tmp_path, count=1)

    assert payload["party"]["public_preview"]["count"] == 1


def test_party_count_four_works(tmp_path: Path) -> None:
    payload = _sample_payload(tmp_path, count=4)

    assert payload["party"]["public_preview"]["count"] == 4
    assert len(payload["party"]["runner_actor_plans"]) == 4


def test_party_count_zero_rejects(tmp_path: Path) -> None:
    output_json = tmp_path / "selection.json"
    exit_code = run_ai_sandbox_selection_preview(
        [
            "--sample",
            "fog-hotel",
            "--investigators",
            "0",
            "--output-json",
            str(output_json),
        ],
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )

    assert exit_code == 2
    assert not output_json.exists()


def test_party_count_five_rejects(tmp_path: Path) -> None:
    exit_code = run_ai_sandbox_selection_preview(
        ["--sample", "fog-hotel", "--investigators", "5"],
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )

    assert exit_code == 2


def test_seed_output_is_deterministic(tmp_path: Path) -> None:
    first = _sample_payload(tmp_path, count=2, seed="same")
    second = _sample_payload(tmp_path, count=2, seed="same")

    assert first["fingerprints"] == second["fingerprints"]


def test_different_seed_changes_party_fingerprint_or_actor_plan(tmp_path: Path) -> None:
    first = _sample_payload(tmp_path, count=2, seed="a")
    second = _sample_payload(tmp_path, count=2, seed="b")

    assert (
        first["fingerprints"]["party"] != second["fingerprints"]["party"]
        or first["party"]["runner_actor_plans"] != second["party"]["runner_actor_plans"]
    )


def test_actor_ids_stable_and_unique(tmp_path: Path) -> None:
    payload = _sample_payload(tmp_path, count=4)
    actor_ids = [actor["actor_id"] for actor in payload["party"]["runner_actor_plans"]]

    assert actor_ids == [
        "ai-investigator-1",
        "ai-investigator-2",
        "ai-investigator-3",
        "ai-investigator-4",
    ]
    assert len(actor_ids) == len(set(actor_ids))


def test_runner_actor_plans_exclude_private_background(tmp_path: Path) -> None:
    payload = _sample_payload(tmp_path)
    serialized = json.dumps(payload["party"]["runner_actor_plans"], ensure_ascii=False)

    assert "private_background" not in serialized
    assert "匿名" not in serialized


def test_model_profile_output_has_no_api_key_bearer_or_cloud_url(tmp_path: Path) -> None:
    payload = _sample_payload(tmp_path)
    serialized = json.dumps(payload["party"]["public_preview"]["model_profile"])

    assert "api_key" not in serialized
    assert "bearer" not in serialized.lower()
    assert "https://" not in serialized.lower()


def test_malicious_input_markdown_escapes_script_text(tmp_path: Path) -> None:
    input_path = tmp_path / "input.json"
    output_md = tmp_path / "preview.md"
    input_path.write_text(
        json.dumps(
            {
                "scenario": {
                    "scenario_id": "scenario-malicious",
                    "title": "<img src=x onerror=alert(1)>",
                    "public_premise": "<script>alert(1)</script>",
                    "initial_visible_facts": ["<b>visible</b>"],
                },
                "investigators": [
                    {
                        "actor_id": "ai-investigator-1",
                        "display_name": "<script>name</script>",
                        "public_background": "<script>bg</script>",
                    }
                ],
                "party": {"count": 1, "random_seed": "evil"},
                "model_profile": {
                    "profile_id": "local-safe",
                    "model_name": "local-safe",
                    "localhost_only": True,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    exit_code = run_ai_sandbox_selection_preview(
        ["--input", str(input_path), "--output-md", str(output_md)],
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )

    assert exit_code == 0
    markdown = output_md.read_text(encoding="utf-8")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in markdown
    assert "<script>alert(1)</script>" not in markdown


def test_cli_has_no_db_or_session_service_import() -> None:
    source = Path(ai_sandbox_selection_preview.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_cli_has_no_provider_shim_or_runtime_model_import() -> None:
    source = Path(ai_sandbox_selection_preview.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_selection_preview.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()


def test_existing_scenario_selection_contract_tests_still_pass_smoke(tmp_path: Path) -> None:
    payload = _sample_payload(tmp_path)

    assert payload["ok"] is True
