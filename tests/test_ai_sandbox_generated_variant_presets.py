from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_generated_party_contract import (
    AiSandboxGeneratedPartyPolicy,
)
from coc_runner.application.ai_sandbox_generated_scenario_contract import (
    AiSandboxGeneratedScenarioPolicy,
)
from coc_runner.application.ai_sandbox_provider_generation_service import (
    DEFAULT_GENERATED_SEED,
    DEFAULT_GENERATED_VARIANT,
    SUPPORTED_GENERATED_VARIANTS,
    AiSandboxProviderGenerationProviderResult,
    AiSandboxProviderGenerationRequest,
    AiSandboxProviderGenerationResult,
    AiSandboxProviderGenerationService,
    generated_variant_fingerprint,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher import (
    run_ai_sandbox_generated_full_auto_m0_launcher,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_replay_viewer import (
    run_ai_sandbox_generated_full_auto_replay_viewer,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_preview import (
    run_ai_sandbox_generated_provider_full_auto_preview,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_report_html import (
    run_ai_sandbox_generated_provider_full_auto_report_html,
)
from scripts.build_generated_full_auto_m0_demo_bundle import run as run_m0_bundle


class VariantGenerationPort:
    def generate_scenario(
        self,
        request_context: dict[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        return AiSandboxProviderGenerationProviderResult.build(
            safe_payload={},
            raw_provider_body="variant-scenario-body-not-persisted",
        )

    def generate_party(
        self,
        request_context: dict[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        return AiSandboxProviderGenerationProviderResult.build(
            safe_payload={"players": request_context["players"]},
            raw_provider_body="variant-party-body-not-persisted",
        )


def test_default_variant_remains_valid() -> None:
    result = _generate()

    assert result.validation.is_valid is True
    assert result.scenario_artifact is not None
    assert result.scenario_artifact.metadata["variant"] == DEFAULT_GENERATED_VARIANT
    assert result.scenario_artifact.metadata["seed"] == DEFAULT_GENERATED_SEED


@pytest.mark.parametrize("variant", SUPPORTED_GENERATED_VARIANTS)
def test_supported_variants_validate(variant: str) -> None:
    result = _generate(variant=variant, seed="case-17")

    assert result.validation.is_valid is True
    assert result.scenario_artifact is not None
    assert AiSandboxGeneratedScenarioPolicy().validate_artifact(result.scenario_artifact).is_valid
    assert result.party_artifact is not None
    assert AiSandboxGeneratedPartyPolicy().validate_artifact(result.party_artifact).is_valid


def test_unsupported_variant_rejected() -> None:
    result = _generate(variant="haunted-lighthouse")

    assert result.validation.is_valid is False
    assert "unsupported_variant" in _codes(result)


@pytest.mark.parametrize("seed", ("../unsafe", "raw_context", ".hidden", "space seed"))
def test_unsafe_seed_rejected(seed: str) -> None:
    result = _generate(seed=seed)

    assert result.validation.is_valid is False
    assert "unsafe_seed" in _codes(result) or "unsafe_request" in _codes(result)


def test_same_variant_and_seed_are_deterministic() -> None:
    first = _generate(variant="locked-museum", seed="amber-7")
    second = _generate(variant="locked-museum", seed="amber-7")

    assert first.generation_fingerprint == second.generation_fingerprint


def test_same_variant_different_seed_changes_generation_fingerprint() -> None:
    first = _generate(variant="fog-hotel", seed="amber-7")
    second = _generate(variant="fog-hotel", seed="brass-9")

    assert first.generation_fingerprint != second.generation_fingerprint
    assert first.scenario_artifact is not None
    assert second.scenario_artifact is not None
    assert first.scenario_artifact.public_premise != second.scenario_artifact.public_premise


def test_different_variant_changes_scenario_flavor() -> None:
    hotel = _generate(variant="fog-hotel", seed="same-1").scenario_artifact
    train = _generate(variant="midnight-train", seed="same-1").scenario_artifact

    assert hotel is not None
    assert train is not None
    assert hotel.public_premise != train.public_premise
    assert hotel.location_refs[0].display_name != train.location_refs[0].display_name
    assert hotel.npc_refs[0].display_name != train.npc_refs[0].display_name
    assert hotel.clue_refs[0].display_name != train.clue_refs[0].display_name


@pytest.mark.parametrize("players", (2, 4))
def test_party_roster_remains_valid_for_supported_player_counts(players: int) -> None:
    result = _generate(variant="locked-museum", seed="roster-2", players=players)

    assert result.party_artifact is not None
    assert len(result.party_artifact.investigator_profiles) == players
    assert AiSandboxGeneratedPartyPolicy().validate_artifact(result.party_artifact).is_valid


def test_generated_full_auto_preview_json_includes_variant_seed_and_fingerprint(
    tmp_path: Path,
) -> None:
    result = _run_preview(tmp_path, variant="locked-museum", seed="amber-7")

    assert result["code"] == 0
    payload = json.loads((tmp_path / "generated-provider-full-auto-run.json").read_text(encoding="utf-8"))
    assert payload["variant"] == "locked-museum"
    assert payload["seed"] == "amber-7"
    assert payload["variant_fingerprint"] == generated_variant_fingerprint(
        "locked-museum",
        "amber-7",
    )
    assert "variant: `locked-museum`" in (
        tmp_path / "generated-provider-full-auto-preview.md"
    ).read_text(encoding="utf-8")


def test_preview_cli_rejects_unsupported_variant(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, variant="haunted-lighthouse")

    assert result["code"] == 2
    assert "--variant" in result["stderr"]


def test_preview_cli_rejects_unsafe_seed(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, seed="../unsafe")

    assert result["code"] == 2
    assert "--seed" in result["stderr"]


def test_launcher_status_and_manifest_include_variant_seed(tmp_path: Path) -> None:
    output_dir = tmp_path / "launcher"
    result = _run_launcher(output_dir, variant="midnight-train", seed="rail-3")

    assert result["code"] == 0
    status = json.loads((output_dir / "generated-full-auto-m0-launcher-status.json").read_text(encoding="utf-8"))
    manifest = json.loads((output_dir / "generated-full-auto-m0-demo-manifest.json").read_text(encoding="utf-8"))
    assert status["variant"] == "midnight-train"
    assert status["seed"] == "rail-3"
    assert manifest["variant"] == "midnight-train"
    assert manifest["seed"] == "rail-3"
    assert status["variant_fingerprint"] == manifest["variant_fingerprint"]


def test_m0_bundle_manifest_includes_variant_seed(tmp_path: Path) -> None:
    output_dir = tmp_path / "bundle"
    result = _run_bundle(output_dir, variant="locked-museum", seed="vault-5")

    assert result["code"] == 0
    manifest = json.loads((output_dir / "generated-full-auto-m0-demo-manifest.json").read_text(encoding="utf-8"))
    assert manifest["variant"] == "locked-museum"
    assert manifest["seed"] == "vault-5"
    assert manifest["variant_fingerprint"] == generated_variant_fingerprint(
        "locked-museum",
        "vault-5",
    )


def test_report_and_replay_viewer_include_variant_seed(tmp_path: Path) -> None:
    preview_dir = tmp_path / "preview"
    assert _run_preview(preview_dir, variant="midnight-train", seed="rail-3")["code"] == 0
    report_html = tmp_path / "report.html"
    replay_html = tmp_path / "replay.html"
    replay_md = tmp_path / "replay.md"

    report_result = _run_report(preview_dir, report_html)
    replay_result = _run_replay(preview_dir, replay_html, replay_md)

    assert report_result["code"] == 0
    assert replay_result["code"] == 0
    assert "midnight-train" in report_html.read_text(encoding="utf-8")
    assert "rail-3" in report_html.read_text(encoding="utf-8")
    assert "midnight-train" in replay_html.read_text(encoding="utf-8")
    assert "rail-3" in replay_md.read_text(encoding="utf-8")


def test_public_outputs_exclude_private_and_raw_provider_bodies(tmp_path: Path) -> None:
    result = _run_preview(tmp_path, variant="locked-museum", seed="vault-5")

    assert result["code"] == 0
    text = "\n".join(
        (tmp_path / name).read_text(encoding="utf-8")
        for name in (
            "generated-provider-full-auto-run.json",
            "generated-provider-full-auto-preview.md",
            "generated-provider-full-auto-run-summary.md",
        )
    )
    assert "variant-scenario-body-not-persisted" not in text
    assert "variant-party-body-not-persisted" not in text
    assert "private_background_fingerprint" not in text
    assert "raw_provider_body_not_persisted" not in text
    assert "KP-only truth raw" not in text


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("not_authoritative", True),
        ("canonical_state_mutated", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_variant_outputs_preserve_non_authoritative_guarantees(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    assert _run_json(tmp_path, variant="locked-museum", seed="vault-5")[field] == expected


def _generate(
    *,
    variant: str = DEFAULT_GENERATED_VARIANT,
    seed: str = DEFAULT_GENERATED_SEED,
    players: int = 2,
) -> AiSandboxProviderGenerationResult:
    return AiSandboxProviderGenerationService().generate(
        AiSandboxProviderGenerationRequest.build(
            players=players,
            variant=variant,
            seed=seed,
        ),
        VariantGenerationPort(),
    )


def _codes(result: AiSandboxProviderGenerationResult) -> set[str]:
    return {violation.code for violation in result.validation.violations}


def _run_json(tmp_path: Path, *, variant: str, seed: str) -> dict[str, Any]:
    assert _run_preview(tmp_path, variant=variant, seed=seed)["code"] == 0
    return json.loads((tmp_path / "generated-provider-full-auto-run.json").read_text(encoding="utf-8"))


def _run_preview(
    output_dir: Path,
    *,
    variant: str = DEFAULT_GENERATED_VARIANT,
    seed: str = DEFAULT_GENERATED_SEED,
) -> dict[str, Any]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_provider_full_auto_preview(
        [
            "--sample",
            "generated-fog-hotel-full-auto",
            "--players",
            "3",
            "--max-rounds",
            "2",
            "--variant",
            variant,
            "--seed",
            seed,
            "--output-dir",
            str(output_dir),
            "--mock-provider",
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--generated-scenario-ack",
            "--generated-party-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=stdout,
        stderr=stderr,
    )
    return {"code": code, "stdout": stdout.getvalue(), "stderr": stderr.getvalue()}


def _run_bundle(output_dir: Path, *, variant: str, seed: str) -> dict[str, Any]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_m0_bundle(
        [
            "--output-dir",
            str(output_dir),
            "--players",
            "3",
            "--max-rounds",
            "2",
            "--variant",
            variant,
            "--seed",
            seed,
            "--mock-provider",
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--generated-scenario-ack",
            "--generated-party-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
            "--skip-screenshot",
        ],
        stdout=stdout,
        stderr=stderr,
    )
    return {"code": code, "stdout": stdout.getvalue(), "stderr": stderr.getvalue()}


def _run_launcher(output_dir: Path, *, variant: str, seed: str) -> dict[str, Any]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_full_auto_m0_launcher(
        [
            "--output-dir",
            str(output_dir),
            "--players",
            "3",
            "--max-rounds",
            "2",
            "--variant",
            variant,
            "--seed",
            seed,
            "--mock-provider",
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--generated-scenario-ack",
            "--generated-party-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
            "--skip-screenshot",
        ],
        stdout=stdout,
        stderr=stderr,
    )
    return {"code": code, "stdout": stdout.getvalue(), "stderr": stderr.getvalue()}


def _run_report(preview_dir: Path, output_html: Path) -> dict[str, Any]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_provider_full_auto_report_html(
        [
            "--run-json",
            str(preview_dir / "generated-provider-full-auto-run.json"),
            "--preview-md",
            str(preview_dir / "generated-provider-full-auto-preview.md"),
            "--summary-md",
            str(preview_dir / "generated-provider-full-auto-run-summary.md"),
            "--output",
            str(output_html),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--generated-scenario-ack",
            "--generated-party-ack",
            "--mock-provider-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=stdout,
        stderr=stderr,
    )
    return {"code": code, "stdout": stdout.getvalue(), "stderr": stderr.getvalue()}


def _run_replay(preview_dir: Path, output_html: Path, output_md: Path) -> dict[str, Any]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_ai_sandbox_generated_full_auto_replay_viewer(
        [
            "--run-json",
            str(preview_dir / "generated-provider-full-auto-run.json"),
            "--preview-md",
            str(preview_dir / "generated-provider-full-auto-preview.md"),
            "--summary-md",
            str(preview_dir / "generated-provider-full-auto-run-summary.md"),
            "--output-html",
            str(output_html),
            "--output-md",
            str(output_md),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--non-authoritative-ack",
            "--no-db-write",
            "--no-real-provider",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
        ],
        stdout=stdout,
        stderr=stderr,
    )
    return {"code": code, "stdout": stdout.getvalue(), "stderr": stderr.getvalue()}
