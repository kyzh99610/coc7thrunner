from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType


def _load_smoke_module() -> ModuleType:
    script_path = Path("scripts/run_provider_real_mode_fake_server_smoke.py")
    spec = importlib.util.spec_from_file_location(
        "run_provider_real_mode_fake_server_smoke",
        script_path,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _artifact_text(output_dir: Path) -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in (
            output_dir / "provider-one-round-run.json",
            output_dir / "provider-one-round-preview.md",
            output_dir / "provider-one-round-run-summary.md",
            output_dir / "provider-real-mode-fake-server-smoke.json",
            output_dir / "provider-real-mode-fake-server-smoke.md",
        )
        if path.exists()
    )


def test_fake_server_smoke_helper_generates_artifacts(tmp_path: Path) -> None:
    module = _load_smoke_module()

    metadata = module.run_provider_real_mode_fake_server_smoke(output_dir=tmp_path)

    assert metadata["success"] is True
    assert (tmp_path / "provider-one-round-run.json").is_file()
    assert (tmp_path / "provider-one-round-preview.md").is_file()
    assert (tmp_path / "provider-one-round-run-summary.md").is_file()
    assert (tmp_path / "provider-real-mode-fake-server-smoke.json").is_file()
    assert (tmp_path / "provider-real-mode-fake-server-smoke.md").is_file()


def test_fake_server_smoke_helper_records_call_count_and_transport(tmp_path: Path) -> None:
    module = _load_smoke_module()

    metadata = module.run_provider_real_mode_fake_server_smoke(output_dir=tmp_path)

    assert metadata["fake_server_call_count"] == 3
    assert metadata["provider_called_count"] == 3
    assert metadata["actual_http_transport"] is True
    assert metadata["test_http_server"] is True
    assert metadata["controlled_test_transport"] is True
    assert metadata["real_provider_called"] is True
    assert metadata["real_provider_called_scope"] == "fake_http_server_only"
    assert metadata["actor_call_order"] == ["keeper", "investigator-1", "investigator-2"]


def test_fake_server_smoke_metadata_keeps_external_boundaries(tmp_path: Path) -> None:
    module = _load_smoke_module()

    metadata = module.run_provider_real_mode_fake_server_smoke(output_dir=tmp_path)

    assert metadata["production_provider_called"] is False
    assert metadata["real_provider_external_call"] is False
    assert metadata["raw_provider_body_persisted"] is False
    assert metadata["db_written"] is False
    assert metadata["process_manager_used"] is False
    assert metadata["process_manager_started"] is False
    assert metadata["shim_started"] is False
    assert metadata["model_started"] is False
    assert metadata["retry_used"] is False
    assert metadata["canonical_state_mutated"] is False


def test_fake_server_smoke_json_metadata_written(tmp_path: Path) -> None:
    module = _load_smoke_module()

    metadata = module.run_provider_real_mode_fake_server_smoke(output_dir=tmp_path)
    written = json.loads(
        (tmp_path / "provider-real-mode-fake-server-smoke.json").read_text(
            encoding="utf-8"
        )
    )

    assert written["success"] is True
    assert written["fake_server_call_count"] == metadata["fake_server_call_count"]
    assert written["production_provider_called"] is False


def test_fake_server_smoke_artifacts_exclude_forbidden_markers(tmp_path: Path) -> None:
    module = _load_smoke_module()

    module.run_provider_real_mode_fake_server_smoke(output_dir=tmp_path)
    text = _artifact_text(tmp_path)
    normalized = (
        text.replace('"table_loop_used": false', '"allowed-table-loop-used": false')
        .replace('"no_table_loop": true', '"no-table-loop": true')
        .replace("table_loop_used=false", "allowed-table-loop-used=false")
        .replace("no_table_loop=true", "no-table-loop=true")
        .replace("raw provider body never persisted", "provider body never persisted")
        .replace('"raw_provider_body_persisted": false', '"provider-body-persisted": false')
        .replace("raw_provider_body_persisted=false", "provider-body-persisted=false")
    )

    for marker in (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "private_notes",
        "secret_state_refs",
        "AI_PLAYER_SECRET_MARKER",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "data/coc_runner.db",
        "production AI enabled",
        "autonomous canonical",
    ):
        assert marker.casefold() not in normalized.casefold()


def test_fake_server_smoke_helper_source_has_no_runtime_or_authoritative_imports() -> None:
    source = Path("scripts/run_provider_real_mode_fake_server_smoke.py").read_text(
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
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
        "local_provider",
    )
    lowered = import_lines.casefold()
    for marker in forbidden_import_fragments:
        assert marker.casefold() not in lowered
