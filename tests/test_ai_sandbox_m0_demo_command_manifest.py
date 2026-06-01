from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_m0_demo_command_manifest import (
    AiSandboxM0DemoCommandManifest,
    AiSandboxM0DemoCommandManifestPolicy,
    AiSandboxM0DemoCommandManifestViolationCode,
    build_generated_full_auto_m0_demo_command_manifest,
)


POLICY = AiSandboxM0DemoCommandManifestPolicy()


def test_command_manifest_builds() -> None:
    manifest = _manifest()

    assert manifest.manifest_id == "generated-full-auto-m0-demo-command-manifest"
    assert POLICY.validate_manifest(manifest).is_valid


def test_manifest_has_twelve_command_entries() -> None:
    assert len(_manifest().entries) == 12


@pytest.mark.parametrize(
    "command_id",
    (
        "launch_m0_demo_bundle",
        "run_m0_demo_visual_smoke",
        "open_m0_demo_index",
        "open_replay_viewer_path",
        "build_variant_gallery",
        "run_variant_gallery_visual_smoke",
        "open_variant_gallery_path",
        "open_telemetry_diagnostic_gallery_path",
        "run_real_provider_manual_smoke_template",
        "copy_openai_compatible_manual_smoke_template",
        "copy_ollama_generate_manual_smoke_template",
        "copy_llama_cpp_completion_manual_smoke_template",
    ),
)
def test_required_command_entry_exists(command_id: str) -> None:
    assert command_id in _entries_by_id()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("copy_only", True),
        ("exec_bound", False),
        ("mutation_callback_bound", False),
        ("requires_operator_action", True),
        ("sandbox_only", True),
        ("not_authoritative", True),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_every_entry_has_required_boundary_flag(field: str, expected: object) -> None:
    assert all(getattr(entry, field) is expected for entry in _manifest().entries)


def test_launch_command_references_m0_launcher_module() -> None:
    entry = _entries_by_id()["launch_m0_demo_bundle"]

    assert "coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher" in entry.command_text


def test_launch_command_contains_explicit_display_locale() -> None:
    entry = _entries_by_id()["launch_m0_demo_bundle"]

    assert "--display-locale zh-CN" in entry.command_text


@pytest.mark.parametrize(
    "flag",
    (
        "--mock-provider",
        "--generated-scenario-ack",
        "--generated-party-ack",
        "--no-real-provider",
        "--no-db-write",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ),
)
def test_launch_command_contains_required_boundary_flags(flag: str) -> None:
    entry = _entries_by_id()["launch_m0_demo_bundle"]

    assert flag in entry.command_text


def test_visual_smoke_command_references_bundle_smoke_helper() -> None:
    entry = _entries_by_id()["run_m0_demo_visual_smoke"]

    assert "visual_smoke_generated_full_auto_m0_demo_bundle.py" in entry.command_text


def test_open_index_command_references_generated_index() -> None:
    entry = _entries_by_id()["open_m0_demo_index"]

    assert "generated-full-auto-m0-demo-index.html" in entry.command_text


def test_open_replay_viewer_command_references_generated_viewer() -> None:
    entry = _entries_by_id()["open_replay_viewer_path"]

    assert "generated-full-auto-replay-viewer.html" in entry.command_text


def test_open_replay_viewer_command_is_copy_only_and_disabled() -> None:
    entry = _entries_by_id()["open_replay_viewer_path"]

    assert entry.copy_only is True
    assert entry.exec_bound is False
    assert entry.mutation_callback_bound is False
    assert entry.requires_operator_action is True


def test_gallery_build_command_references_gallery_builder() -> None:
    entry = _entries_by_id()["build_variant_gallery"]

    assert "build_generated_full_auto_variant_gallery.py" in entry.command_text


def test_gallery_build_command_contains_explicit_display_locale() -> None:
    entry = _entries_by_id()["build_variant_gallery"]

    assert "--display-locale zh-CN" in entry.command_text


def test_gallery_smoke_command_references_gallery_visual_smoke() -> None:
    entry = _entries_by_id()["run_variant_gallery_visual_smoke"]

    assert "visual_smoke_generated_full_auto_variant_gallery.py" in entry.command_text


def test_gallery_path_command_references_gallery_index() -> None:
    entry = _entries_by_id()["open_variant_gallery_path"]

    assert "generated-full-auto-variant-gallery-index.html" in entry.command_text


def test_gallery_commands_are_copy_only_and_disabled() -> None:
    for command_id in (
        "build_variant_gallery",
        "run_variant_gallery_visual_smoke",
        "open_variant_gallery_path",
    ):
        entry = _entries_by_id()[command_id]

        assert entry.copy_only is True
        assert entry.exec_bound is False
        assert entry.mutation_callback_bound is False
        assert entry.requires_operator_action is True
        assert entry.db_written is False
        assert entry.review_enqueued is False
        assert entry.canonical_state_mutated is False
        assert entry.table_loop_used is False


def test_telemetry_diagnostic_gallery_path_command_references_gallery() -> None:
    entry = _entries_by_id()["open_telemetry_diagnostic_gallery_path"]

    assert "cyber-cricket-telemetry-diagnostic-gallery.html" in entry.command_text


def test_telemetry_diagnostic_gallery_path_command_is_copy_only_and_disabled() -> None:
    entry = _entries_by_id()["open_telemetry_diagnostic_gallery_path"]

    assert entry.copy_only is True
    assert entry.exec_bound is False
    assert entry.mutation_callback_bound is False
    assert entry.requires_operator_action is True
    assert entry.db_written is False
    assert entry.review_enqueued is False
    assert entry.canonical_state_mutated is False
    assert entry.table_loop_used is False
    assert entry.behavior_memory_updated is False


def test_real_provider_template_references_manual_smoke_helper() -> None:
    entry = _entries_by_id()["run_real_provider_manual_smoke_template"]

    assert "run_generated_provider_full_auto_real_provider_manual_smoke.py" in entry.command_text


def test_real_provider_template_contains_localhost_placeholder() -> None:
    entry = _entries_by_id()["run_real_provider_manual_smoke_template"]

    assert "http://127.0.0.1:<PORT>/<ENDPOINT>" in entry.command_text


@pytest.mark.parametrize(
    ("command_id", "preset"),
    (
        ("copy_openai_compatible_manual_smoke_template", "openai-compatible-chat"),
        ("copy_ollama_generate_manual_smoke_template", "ollama-generate"),
        ("copy_llama_cpp_completion_manual_smoke_template", "llama-cpp-completion"),
    ),
)
def test_manual_smoke_templates_reference_provider_preset(
    command_id: str,
    preset: str,
) -> None:
    entry = _entries_by_id()[command_id]

    assert f"--provider-preset {preset}" in entry.command_text


@pytest.mark.parametrize(
    "command_id",
    (
        "copy_openai_compatible_manual_smoke_template",
        "copy_ollama_generate_manual_smoke_template",
        "copy_llama_cpp_completion_manual_smoke_template",
    ),
)
def test_manual_smoke_templates_reference_helper_and_localhost_placeholder(
    command_id: str,
) -> None:
    entry = _entries_by_id()[command_id]

    assert "run_generated_provider_full_auto_real_provider_manual_smoke.py" in entry.command_text
    assert "http://127.0.0.1:<PORT>/<ENDPOINT>" in entry.command_text
    assert "--players 2" in entry.command_text
    assert "--max-rounds 1" in entry.command_text


@pytest.mark.parametrize(
    "flag",
    (
        "--localhost-provider-ack",
        "--shim-model-already-running-ack",
        "--operator-verified-endpoint-ack",
        "--raw-body-never-persisted-ack",
        "--no-process-manager",
        "--no-retry",
        "--no-db-write",
        "--no-review-enqueue",
        "--no-canonical-mutation",
        "--no-table-loop",
    ),
)
def test_manual_smoke_templates_contain_required_ack_flags(flag: str) -> None:
    for command_id in (
        "copy_openai_compatible_manual_smoke_template",
        "copy_ollama_generate_manual_smoke_template",
        "copy_llama_cpp_completion_manual_smoke_template",
    ):
        assert flag in _entries_by_id()[command_id].command_text


@pytest.mark.parametrize(
    "command_id",
    (
        "copy_openai_compatible_manual_smoke_template",
        "copy_ollama_generate_manual_smoke_template",
        "copy_llama_cpp_completion_manual_smoke_template",
    ),
)
def test_manual_smoke_templates_contain_explicit_display_locale(
    command_id: str,
) -> None:
    entry = _entries_by_id()[command_id]

    assert "--display-locale zh-CN" in entry.command_text


def test_manual_smoke_templates_are_copy_only_and_disabled() -> None:
    for command_id in (
        "copy_openai_compatible_manual_smoke_template",
        "copy_ollama_generate_manual_smoke_template",
        "copy_llama_cpp_completion_manual_smoke_template",
    ):
        entry = _entries_by_id()[command_id]

        assert entry.copy_only is True
        assert entry.exec_bound is False
        assert entry.mutation_callback_bound is False
        assert entry.requires_operator_action is True
        assert entry.db_written is False
        assert entry.review_enqueued is False
        assert entry.canonical_state_mutated is False
        assert entry.table_loop_used is False
        assert entry.behavior_memory_updated is False


def test_manual_smoke_templates_no_longer_claim_locale_is_inherited_only() -> None:
    for command_id in (
        "run_real_provider_manual_smoke_template",
        "copy_openai_compatible_manual_smoke_template",
        "copy_ollama_generate_manual_smoke_template",
        "copy_llama_cpp_completion_manual_smoke_template",
    ):
        entry = _entries_by_id()[command_id]

        assert "display_locale inherited from generated artifact path when supported" not in (
            entry.description
        )
        assert "display_locale inherited from generated artifact path when supported" not in (
            entry.command_text
        )
        assert "display_locale_note" not in dict(entry.metadata or {})


def test_command_manifest_exposes_locale_metadata() -> None:
    metadata = _manifest().metadata or {}

    assert metadata["display_locale"] == "zh-CN"
    assert metadata["language_preference"] == "zh-CN-first"
    assert metadata["localized_copy_profile"] == "zh-CN-dev-preview"


def test_command_manifest_exposes_real_provider_readiness_metadata() -> None:
    readiness = _manifest().real_provider_readiness

    assert readiness.readiness_status == "not_ready_missing_endpoint"
    assert readiness.ready_to_run is False
    assert readiness.provider_called is False
    assert readiness.exec_bound is False
    assert readiness.mutation_callback_bound is False


@pytest.mark.parametrize(
    "requirement",
    (
        "operator-provided localhost endpoint",
        "provider preset selected",
        "shim/model already running",
        "operator-verified endpoint",
        "raw provider body never persisted",
        "no process manager",
        "no retry",
        "no DB write",
        "no review enqueue",
        "no canonical mutation",
        "no table-loop",
    ),
)
def test_real_provider_readiness_includes_required_preflight(requirement: str) -> None:
    assert requirement in _manifest().real_provider_readiness.missing_requirements


@pytest.mark.parametrize(
    "preset",
    (
        "openai-compatible-chat",
        "ollama-generate",
        "llama-cpp-completion",
    ),
)
def test_real_provider_readiness_includes_available_presets(preset: str) -> None:
    assert preset in _manifest().real_provider_readiness.available_provider_presets


def test_real_provider_readiness_includes_first_run_limits() -> None:
    readiness = _manifest().real_provider_readiness

    assert readiness.suggested_players == 2
    assert readiness.suggested_max_rounds == 1


@pytest.mark.parametrize(
    "no_go",
    (
        "Do not guess endpoint",
        "Do not auto-start model",
        "Do not use non-localhost provider",
        "Do not persist raw provider body",
    ),
)
def test_real_provider_readiness_includes_no_go(no_go: str) -> None:
    assert no_go in _manifest().real_provider_readiness.no_go


def test_command_manifest_rejects_non_localhost_real_provider_url() -> None:
    with pytest.raises(ValueError, match="non_localhost_url_rejected"):
        build_generated_full_auto_m0_demo_command_manifest(
            real_provider_base_url="https://example.com/v1/chat/completions"
        )


def test_command_manifest_rejects_production_db_path() -> None:
    with pytest.raises(ValueError, match="production_db_path_rejected"):
        build_generated_full_auto_m0_demo_command_manifest(
            output_dir_label=r"data\coc_runner.db"
        )


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "authoritative_apply",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ),
)
def test_command_manifest_rejects_forbidden_marker(marker: str) -> None:
    manifest = _manifest_with_changed_entry(command_text=f"safe command {marker}")
    validation = POLICY.validate_manifest(manifest)

    assert not validation.is_valid
    assert _has_code(
        validation.violations,
        AiSandboxM0DemoCommandManifestViolationCode.FORBIDDEN_MARKER_REJECTED,
    )


def test_manifest_fingerprint_is_deterministic() -> None:
    assert _manifest().manifest_fingerprint == _manifest().manifest_fingerprint


def test_source_has_no_process_execution_apis() -> None:
    source = _source_text()

    for marker in ("import subprocess", "Popen(", "os.system", "Start-Process", ".run("):
        assert marker not in source


def test_source_has_no_runtime_service_imports() -> None:
    import_lines = "\n".join(
        line for line in _source_text().splitlines() if line.startswith(("import ", "from "))
    ).casefold()
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines))

    for forbidden in ("provider", "shim", "model", "api", "db", "review", "approve"):
        assert forbidden not in import_tokens


def _manifest() -> AiSandboxM0DemoCommandManifest:
    return build_generated_full_auto_m0_demo_command_manifest()


def _entries_by_id():
    return {entry.command_id: entry for entry in _manifest().entries}


def _manifest_with_changed_entry(**changes: object) -> AiSandboxM0DemoCommandManifest:
    manifest = _manifest()
    changed = replace(manifest.entries[0], **changes)
    return replace(manifest, entries=(changed, *manifest.entries[1:]))


def _has_code(violations, code: AiSandboxM0DemoCommandManifestViolationCode) -> bool:
    return any(violation.code == code for violation in violations)


def _source_text() -> str:
    return Path(
        "src/coc_runner/application/ai_sandbox_m0_demo_command_manifest.py"
    ).read_text(encoding="utf-8")
