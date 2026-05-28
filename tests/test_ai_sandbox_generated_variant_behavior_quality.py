from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from coc_runner.application.ai_sandbox_provider_generation_service import (
    AiSandboxProviderGenerationProviderResult,
    AiSandboxProviderGenerationRequest,
    AiSandboxProviderGenerationResult,
    AiSandboxProviderGenerationService,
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
from scripts.build_generated_full_auto_variant_gallery import run as run_gallery


class BehaviorGenerationPort:
    def generate_scenario(
        self,
        request_context: dict[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        return AiSandboxProviderGenerationProviderResult.build(
            safe_payload={},
            raw_provider_body="behavior-scenario-raw-body-not-persisted",
        )

    def generate_party(
        self,
        request_context: dict[str, Any],
    ) -> AiSandboxProviderGenerationProviderResult:
        return AiSandboxProviderGenerationProviderResult.build(
            safe_payload={"players": request_context["players"]},
            raw_provider_body="behavior-party-raw-body-not-persisted",
        )


VARIANT_EXPECTATIONS = {
    "fog-hotel": {
        "scenario_terms": ("hotel", "fog", "missing guest"),
        "party_terms": ("jazz singer informant", "occult photojournalist"),
        "cue_terms": ("san_check_suggested", "keeper_adjudication_needed"),
        "clue_terms": ("testimony", "guest ledger", "Room 313 evidence"),
        "pacing": "slow-burn claustrophobic witness pressure",
    },
    "locked-museum": {
        "scenario_terms": ("museum", "locked exhibit", "artifact", "archive", "security"),
        "party_terms": ("museum provenance researcher", "night watch radio hobbyist"),
        "cue_terms": ("clue_discovered", "clue_missed_or_uncertain"),
        "clue_terms": ("exhibit label", "archive record", "security log", "hidden mechanism"),
        "pacing": "puzzle-forward evidence-chain methodical pressure",
    },
    "midnight-train": {
        "scenario_terms": ("train", "carriage", "midnight", "passenger", "timetable"),
        "party_terms": ("signal tower mechanic", "dining car singer informant"),
        "cue_terms": ("combat_or_chase_possible", "dice_required"),
        "clue_terms": ("ticket", "carriage", "conductor", "timetable", "passenger rumor"),
        "pacing": "urgent mobile time-pressure escalation",
    },
}


@pytest.mark.parametrize("variant", tuple(VARIANT_EXPECTATIONS))
def test_variant_behavior_summary_exists(variant: str) -> None:
    summary = _behavior_summary(_generate(variant=variant))

    assert summary["behavior_label"]
    assert summary["summary"]
    assert summary["variant_behavior_fingerprint"]


@pytest.mark.parametrize("variant", tuple(VARIANT_EXPECTATIONS))
def test_variant_scenario_summary_uses_expected_theme_terms(variant: str) -> None:
    summary = _behavior_summary(_generate(variant=variant))
    text = _joined(summary["summary"], summary["scenario_focus_labels"])

    for term in VARIANT_EXPECTATIONS[variant]["scenario_terms"]:
        assert term.casefold() in text.casefold()


@pytest.mark.parametrize("variant", tuple(VARIANT_EXPECTATIONS))
def test_variant_party_first_two_profiles_match_behavior_profile(variant: str) -> None:
    result = _generate(variant=variant, players=2)
    assert result.party_artifact is not None
    profile_text = _joined(
        *(
            f"{profile.archetype} {profile.occupation} {profile.skill_focus_tags}"
            for profile in result.party_artifact.investigator_profiles
        )
    )

    for term in VARIANT_EXPECTATIONS[variant]["party_terms"]:
        assert term.casefold() in profile_text.casefold()


@pytest.mark.parametrize("variant", tuple(VARIANT_EXPECTATIONS))
def test_variant_rule_cue_profile_matches_expected_pressure(variant: str) -> None:
    summary = _behavior_summary(_generate(variant=variant))

    assert set(VARIANT_EXPECTATIONS[variant]["cue_terms"]).issubset(
        set(summary["rule_cue_profile"])
    )


@pytest.mark.parametrize("variant", tuple(VARIANT_EXPECTATIONS))
def test_variant_clue_progression_labels_match_expected_path(variant: str) -> None:
    summary = _behavior_summary(_generate(variant=variant))
    text = _joined(summary["clue_progression_labels"])

    for term in VARIANT_EXPECTATIONS[variant]["clue_terms"]:
        assert term.casefold() in text.casefold()


def test_variants_have_distinct_pacing_rule_profiles_clue_labels_and_party_sets() -> None:
    results = {variant: _generate(variant=variant) for variant in VARIANT_EXPECTATIONS}
    summaries = {variant: _behavior_summary(result) for variant, result in results.items()}

    assert len({summary["kp_pacing_label"] for summary in summaries.values()}) == 3
    assert len({tuple(summary["rule_cue_profile"]) for summary in summaries.values()}) == 3
    assert len({tuple(summary["clue_progression_labels"]) for summary in summaries.values()}) == 3
    assert len({_party_archetype_set(result) for result in results.values()}) == 3


def test_same_variant_seed_is_deterministic_and_new_seed_changes_safe_details() -> None:
    first = _generate(variant="midnight-train", seed="rail-13")
    second = _generate(variant="midnight-train", seed="rail-13")
    changed = _generate(variant="midnight-train", seed="rail-14")

    assert first.generation_fingerprint == second.generation_fingerprint
    assert first.generation_fingerprint != changed.generation_fingerprint
    assert _behavior_summary(first)["rule_cue_profile"] == _behavior_summary(changed)[
        "rule_cue_profile"
    ]


def test_preview_json_and_markdown_include_variant_behavior_summary(tmp_path: Path) -> None:
    assert _run_preview(tmp_path, variant="locked-museum", seed="vault-5")["code"] == 0

    payload = _run_json(tmp_path)
    preview = (tmp_path / "generated-provider-full-auto-preview.md").read_text(
        encoding="utf-8"
    )
    assert payload["variant_behavior_summary"]["kp_pacing_label"] == (
        "puzzle-forward evidence-chain methodical pressure"
    )
    assert "Variant behavior summary" in preview
    assert "security log" in preview


def test_report_and_replay_viewer_include_variant_behavior_summary(tmp_path: Path) -> None:
    preview_dir = tmp_path / "preview"
    assert _run_preview(preview_dir, variant="midnight-train", seed="rail-13")["code"] == 0
    report_html = tmp_path / "report.html"
    replay_html = tmp_path / "replay.html"
    replay_md = tmp_path / "replay.md"

    assert _run_report(preview_dir, report_html)["code"] == 0
    assert _run_replay(preview_dir, replay_html, replay_md)["code"] == 0

    assert "Variant behavior summary" in report_html.read_text(encoding="utf-8")
    assert "Rule cue profile" in report_html.read_text(encoding="utf-8")
    assert "Clue progression labels" in report_html.read_text(encoding="utf-8")
    assert "combat_or_chase_possible" in report_html.read_text(encoding="utf-8")
    assert "Variant behavior summary" in replay_html.read_text(encoding="utf-8")
    assert "Rule cue profile" in replay_html.read_text(encoding="utf-8")
    assert "Clue progression labels" in replay_md.read_text(encoding="utf-8")
    assert "passenger rumor" in replay_md.read_text(encoding="utf-8")


def test_gallery_manifest_and_index_surface_behavior_labels(tmp_path: Path) -> None:
    output_dir = tmp_path / "gallery"
    assert _run_gallery(output_dir)["code"] == 0

    manifest = json.loads(
        (output_dir / "generated-full-auto-variant-gallery-manifest.json").read_text(
            encoding="utf-8"
        )
    )
    index = (output_dir / "generated-full-auto-variant-gallery-index.html").read_text(
        encoding="utf-8"
    )
    assert all(entry["variant_behavior_label"] for entry in manifest["variants"])
    assert "Variant behavior summary" in index
    assert "Rule cue profile" in index
    assert "Clue progression labels" in index


def test_public_outputs_exclude_raw_private_and_authoritative_markers(tmp_path: Path) -> None:
    assert _run_preview(tmp_path, variant="fog-hotel", seed="seed-fog-1")["code"] == 0
    text = "\n".join(
        (tmp_path / name).read_text(encoding="utf-8")
        for name in (
            "generated-provider-full-auto-run.json",
            "generated-provider-full-auto-preview.md",
            "generated-provider-full-auto-run-summary.md",
        )
    )

    for marker in (
        "behavior-scenario-raw-body-not-persisted",
        "behavior-party-raw-body-not-persisted",
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ):
        assert marker not in text
    payload = _run_json(tmp_path)
    assert payload["not_authoritative"] is True
    assert payload["canonical_state_mutated"] is False
    assert payload["db_written"] is False
    assert payload["review_enqueued"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False


def test_source_has_no_runtime_service_imports() -> None:
    source = "\n".join(
        Path(path).read_text(encoding="utf-8")
        for path in (
            "src/coc_runner/application/ai_sandbox_provider_generation_service.py",
            "src/coc_runner/cli/ai_sandbox_generated_provider_full_auto_preview.py",
        )
    )
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    ).casefold()
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines))

    for forbidden in (
        "shim",
        "model_process",
        "db",
        "database",
        "review",
        "approve",
        "table_loop",
    ):
        assert forbidden not in import_tokens


def _generate(
    *,
    variant: str,
    seed: str = "behavior-7",
    players: int = 2,
) -> AiSandboxProviderGenerationResult:
    return AiSandboxProviderGenerationService().generate(
        AiSandboxProviderGenerationRequest.build(
            players=players,
            variant=variant,
            seed=seed,
        ),
        BehaviorGenerationPort(),
    )


def _behavior_summary(result: AiSandboxProviderGenerationResult) -> dict[str, Any]:
    assert result.scenario_artifact is not None
    metadata = dict(result.scenario_artifact.metadata or {})
    return {
        "behavior_label": metadata["variant_behavior_label"],
        "summary": metadata["variant_behavior_summary"],
        "scenario_focus_labels": _split_pipe(metadata["scenario_focus_labels"]),
        "kp_pacing_label": metadata["kp_pacing_label"],
        "rule_cue_profile": _split_csv(metadata["rule_cue_profile"]),
        "clue_progression_labels": _split_pipe(metadata["clue_progression_labels"]),
        "pressure_type": metadata["pressure_type"],
        "variant_behavior_fingerprint": metadata["variant_behavior_fingerprint"],
    }


def _party_archetype_set(result: AiSandboxProviderGenerationResult) -> tuple[str, ...]:
    assert result.party_artifact is not None
    return tuple(
        sorted(profile.archetype for profile in result.party_artifact.investigator_profiles)
    )


def _run_preview(output_dir: Path, *, variant: str, seed: str) -> dict[str, Any]:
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


def _run_gallery(output_dir: Path) -> dict[str, Any]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run_gallery(
        [
            "--output-dir",
            str(output_dir),
            "--variant",
            "fog-hotel:seed-fog-1",
            "--variant",
            "locked-museum:vault-5",
            "--variant",
            "midnight-train:rail-13",
            "--players",
            "3",
            "--max-rounds",
            "2",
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


def _run_json(output_dir: Path) -> dict[str, Any]:
    return json.loads(
        (output_dir / "generated-provider-full-auto-run.json").read_text(encoding="utf-8")
    )


def _split_csv(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _split_pipe(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split("|") if part.strip())


def _joined(*values: Any) -> str:
    return " ".join(
        " ".join(str(item) for item in value)
        if isinstance(value, (list, tuple, set))
        else str(value)
        for value in values
    )
