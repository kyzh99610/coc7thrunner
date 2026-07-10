from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from scripts.build_generated_full_auto_variant_gallery import (
    _scan_forbidden_text,
    run,
)


GALLERY_FLAGS = (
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
)

VARIANT_SPECS = (
    "fog-hotel:seed-fog-1",
    "locked-museum:vault-5",
    "midnight-train:rail-13",
)


class GalleryResult:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.output_dir = Path(payload["manifest_path"]).parent
        self.index_html_path = Path(payload["index_html_path"])
        self.index_md_path = Path(payload["index_md_path"])
        self.manifest_path = Path(payload["manifest_path"])
        self.smoke_json_path = Path(payload["smoke_json_path"])
        self.smoke_md_path = Path(payload["smoke_md_path"])
        self.index_html = self.index_html_path.read_text(encoding="utf-8")
        self.index_md = self.index_md_path.read_text(encoding="utf-8")
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.smoke = json.loads(self.smoke_json_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def gallery(tmp_path_factory: pytest.TempPathFactory) -> GalleryResult:
    output_dir = tmp_path_factory.mktemp("phase28b-gallery")
    result = _run_gallery(output_dir)
    assert result["code"] == 0, result["stderr"]
    return GalleryResult(json.loads(result["stdout"]))


def test_gallery_helper_builds_three_variant_bundles(gallery: GalleryResult) -> None:
    for spec in VARIANT_SPECS:
        label = spec.replace(":", "_")
        assert (gallery.output_dir / label / "generated-full-auto-m0-demo-manifest.json").exists()


def test_gallery_writes_index_html(gallery: GalleryResult) -> None:
    assert gallery.index_html_path.exists()


def test_gallery_writes_index_markdown(gallery: GalleryResult) -> None:
    assert gallery.index_md_path.exists()


def test_gallery_writes_manifest_json(gallery: GalleryResult) -> None:
    assert gallery.manifest_path.exists()


def test_gallery_writes_smoke_json_and_markdown(gallery: GalleryResult) -> None:
    assert gallery.smoke_json_path.exists()
    assert gallery.smoke_md_path.exists()


@pytest.mark.parametrize("variant", ("fog-hotel", "locked-museum", "midnight-train"))
def test_manifest_includes_expected_variants(
    gallery: GalleryResult,
    variant: str,
) -> None:
    assert variant in {entry["variant"] for entry in gallery.manifest["variants"]}


@pytest.mark.parametrize(
    "field",
    (
        "seed",
        "variant_fingerprint",
        "run_fingerprint",
        "generation_fingerprint",
        "integrated_fingerprint",
        "report_path_label",
        "replay_viewer_path_label",
        "bundle_index_path_label",
        "top_action_intents",
        "top_scene_progression_tags",
        "action_choice_reason_label",
        "action_diversity_score",
        "action_coherence_score",
        "variant_action_profile_match",
        "previous_turn_link_present",
        "battle_log_profile_label",
        "battle_log_profile_label_zh",
        "round_battle_log_summary_label",
        "round_battle_log_summary_label_zh",
        "round_next_hook_label",
        "round_next_hook_label_zh",
        "operator_highlight_summary_label",
        "operator_highlight_summary_label_zh",
        "operator_highlight_type",
        "operator_highlight_type_zh",
        "operator_attention_item_count",
    ),
)
def test_each_variant_entry_has_required_fields(
    gallery: GalleryResult,
    field: str,
) -> None:
    assert all(entry[field] for entry in gallery.manifest["variants"])


def test_different_variants_produce_different_scenario_premise_labels(
    gallery: GalleryResult,
) -> None:
    premises = [entry["scenario_premise_label"] for entry in gallery.manifest["variants"]]

    assert len(premises) == len(set(premises))


def test_different_variants_produce_different_variant_fingerprints(
    gallery: GalleryResult,
) -> None:
    fingerprints = [entry["variant_fingerprint"] for entry in gallery.manifest["variants"]]

    assert len(fingerprints) == len(set(fingerprints))


@pytest.mark.parametrize(
    "field",
    (
        "visual_smoke_success",
        "replay_viewer_visual_smoke_success",
        "rule_cues_present",
        "clue_progression_present",
        "run_completed",
    ),
)
def test_every_variant_has_successful_bundle_fields(
    gallery: GalleryResult,
    field: str,
) -> None:
    assert all(entry[field] is True for entry in gallery.manifest["variants"])


def test_variant_gallery_manifest_includes_per_variant_telemetry(
    gallery: GalleryResult,
) -> None:
    for entry in gallery.manifest["variants"]:
        telemetry = entry["cyber_cricket_telemetry"]
        assert telemetry["viewer_readiness_score"] == 100
        assert telemetry["run_quality_label"] == "demo-ready"
        assert telemetry["run_quality_label_zh"] == "可展示 Demo"
        assert "Replayable timeline" in telemetry["viewer_readiness_explanation"]
        assert "clue progression" in telemetry["viewer_readiness_explanation"]
        assert entry["run_quality_label_zh"] == "可展示 Demo"
        assert entry["quality_label_reason"]
        assert entry["recommended_operator_attention"]
        assert entry["viewer_readiness_score"] == 100
        assert entry["run_quality_label"] == "demo-ready"
        assert telemetry["has_action_semantics"] is True
        assert telemetry["player_action_diversity_count"] >= 2
        assert telemetry["scene_progression_count"] >= 2
        assert telemetry["action_repetition_count"] == 0
        assert telemetry["action_diversity_score"] >= 50
        assert telemetry["action_coherence_score"] >= 50
        assert telemetry["variant_action_profile_match"] is True
        assert telemetry["previous_turn_link_present"] is True
        assert telemetry["battle_log_summary_present"] is True
        assert telemetry["round_next_hook_present"] is True
        assert telemetry["operator_highlights_present"] is True
        assert telemetry["handoff_notes_present"] is True
        assert telemetry["operator_attention_item_count"] >= 2


def test_variant_gallery_manifest_includes_action_semantics_summary(
    gallery: GalleryResult,
) -> None:
    for entry in gallery.manifest["variants"]:
        assert entry["has_action_semantics"] is True
        assert entry["top_action_intents"]
        assert entry["top_scene_progression_tags"]
        assert entry["player_action_diversity_count"] >= 2
        assert entry["scene_progression_count"] >= 2
        assert entry["action_choice_reason_label"]
        assert entry["action_repetition_count"] == 0
        assert entry["action_diversity_score"] >= 50
        assert entry["action_coherence_score"] >= 50
        assert entry["variant_action_profile_match"] is True
        assert entry["previous_turn_link_present"] is True


def test_variant_gallery_manifest_includes_battle_log_profile_per_variant(
    gallery: GalleryResult,
) -> None:
    expected = {
        "fog-hotel": ("NPC", "testimony", "social pressure"),
        "locked-museum": ("archive", "object", "evidence"),
        "midnight-train": ("movement", "danger", "urgency"),
    }
    for entry in gallery.manifest["variants"]:
        text = " ".join(
            str(entry.get(field, ""))
            for field in (
                "battle_log_profile_label",
                "battle_log_profile_label_zh",
                "round_battle_log_summary_label",
                "round_battle_log_summary_label_zh",
                "round_next_hook_label",
                "round_next_hook_label_zh",
            )
        )
        assert entry["battle_log_summary_present"] is True
        assert entry["round_next_hook_present"] is True
        for label in expected[entry["variant"]]:
            assert label in text


def test_variant_gallery_manifest_includes_operator_highlight_per_variant(
    gallery: GalleryResult,
) -> None:
    expected = {
        "fog-hotel": ("NPC", "testimony", "social pressure"),
        "locked-museum": ("archive", "object", "evidence"),
        "midnight-train": ("movement", "danger", "urgency"),
    }
    for entry in gallery.manifest["variants"]:
        text = " ".join(
            str(entry.get(field, ""))
            for field in (
                "operator_highlight_summary_label",
                "operator_highlight_summary_label_zh",
                "operator_highlight_type",
                "operator_highlight_type_zh",
            )
        )
        assert entry["operator_highlights_present"] is True
        assert entry["handoff_notes_present"] is True
        assert entry["operator_attention_item_count"] >= 2
        for label in expected[entry["variant"]]:
            assert label in text


def test_variant_gallery_action_semantics_are_variant_specific(
    gallery: GalleryResult,
) -> None:
    intent_sets = {
        entry["variant"]: tuple(entry["top_action_intents"])
        for entry in gallery.manifest["variants"]
    }
    tag_sets = {
        entry["variant"]: tuple(entry["top_scene_progression_tags"])
        for entry in gallery.manifest["variants"]
    }

    assert len(set(intent_sets.values())) == 3
    assert len(set(tag_sets.values())) == 3


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("mock_provider", True),
        ("real_provider_touched", False),
        ("raw_provider_body_persisted", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
    ),
)
def test_gallery_manifest_boundary_fields(
    gallery: GalleryResult,
    field: str,
    expected: object,
) -> None:
    assert gallery.manifest[field] == expected


@pytest.mark.parametrize(
    "required_text",
    (
        "Generated Full-Auto Variant Gallery",
        "Cyber-cricket variant gallery",
        "fog-hotel",
        "locked-museum",
        "midnight-train",
        "Seed",
        "Variant fingerprint",
        "Scenario premise",
        "AI KP + AI PL roster",
        "Open report",
        "Open replay viewer",
        "Open bundle index",
        "CoC rule cue summary",
        "Clue progression",
        "Cyber-cricket telemetry",
        "Operator replay highlights",
        "回放高亮",
        "交接注意点",
        "operator_highlights_present",
        "handoff_notes_present",
        "operator_attention_item_count",
        "viewer_readiness_score",
        "run_quality_label",
        "run_quality_label_zh",
        "Action semantics",
        "行动语义",
        "Battle-log summary",
        "逐轮战报",
        "本轮发生了什么",
        "下一轮钩子",
        "可读回放摘要",
        "battle_log_summary_present",
        "round_next_hook_present",
        "AI PL action intents",
        "Scene progression tags",
        "Action choice reason",
        "行动选择原因",
        "Action coherence",
        "行动连贯性",
        "player_action_diversity_count",
        "scene_progression_count",
        "action_repetition_count",
        "action_diversity_score",
        "action_coherence_score",
        "action coherence score",
        "variant_action_profile_match",
        "previous_turn_link_present",
        "viewer_readiness_explanation",
        "quality_label_reason",
        "recommended_operator_attention",
        "可看性说明",
        "质量标签原因",
        "建议关注点",
        "Sandbox only",
        "Mock provider only",
        "Artifact-only",
        "Not authoritative",
        "No DB write",
        "No real provider",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
        "Requires human review for handoff",
    ),
)
def test_gallery_index_contains_required_text(
    gallery: GalleryResult,
    required_text: str,
) -> None:
    assert required_text in gallery.index_html


def test_gallery_index_has_no_script_tag(gallery: GalleryResult) -> None:
    assert "<script" not in gallery.index_html.casefold()


def test_gallery_index_has_no_external_js(gallery: GalleryResult) -> None:
    html = gallery.index_html.casefold()

    assert 'src="http' not in html
    assert "src='http" not in html


def test_gallery_index_has_no_remote_image(gallery: GalleryResult) -> None:
    html = gallery.index_html.casefold()

    assert "<img" not in html
    assert 'src="http' not in html


def test_gallery_smoke_passed(gallery: GalleryResult) -> None:
    assert gallery.smoke["success"] is True
    assert gallery.smoke["source_success"] is True


def test_rejects_unsupported_variant(tmp_path: Path) -> None:
    result = _run_gallery(tmp_path, variants=("haunted-lighthouse:ghost-1",))

    assert result["code"] == 2
    assert "--variant" in result["stderr"]


def test_rejects_unsafe_seed(tmp_path: Path) -> None:
    result = _run_gallery(tmp_path, variants=("fog-hotel:../unsafe",))

    assert result["code"] == 2
    assert "--variant" in result["stderr"]


def test_rejects_output_traversal(tmp_path: Path) -> None:
    result = _run_gallery(Path("..") / "unsafe")

    assert result["code"] == 2
    assert "traversal" in result["stderr"]


@pytest.mark.parametrize(
    "explicit_negative",
    (
        '"behavior_memory_updated": false',
        "behavior_memory_updated=false",
        "behavior memory updated: false",
        "behavior memory updated=false",
        "behavior memory updated: no",
        "<dt>behavior memory updated</dt><dd>false</dd>",
    ),
)
def test_gallery_scanner_allows_explicit_negative_behavior_memory_fields(
    explicit_negative: str,
) -> None:
    assert _scan_forbidden_text(explicit_negative) is None


@pytest.mark.parametrize(
    "misleading_text",
    (
        "behavior memory updated",
        "behavior memory updated=true",
        "behavior memory updated: true",
        "behavior memory updated successfully",
        "behavior memory updated=false but later updated successfully",
        "some_other_field=false; behavior memory updated",
        "false - behavior memory updated",
    ),
)
def test_gallery_scanner_rejects_ambiguous_or_positive_behavior_memory_claims(
    misleading_text: str,
) -> None:
    assert _scan_forbidden_text(misleading_text) == (
        "misleading phrase found: behavior memory updated"
    )


def test_rejects_data_coc_runner_db_output(tmp_path: Path) -> None:
    result = _run_gallery(tmp_path / "data" / "coc_runner.db")

    assert result["code"] == 2
    assert "Production DB path" in result["stderr"]


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
        "real provider started",
        "review was enqueued",
        "canonical state updated",
        "behavior memory updated",
        "DB write completed",
    ),
)
def test_forbidden_markers_absent_from_gallery_text_artifacts(
    gallery: GalleryResult,
    marker: str,
) -> None:
    text = _artifact_text_without_allowed_boundaries(gallery)

    assert marker not in text


def test_source_has_no_real_provider_or_model_startup_code() -> None:
    source = Path("scripts/build_generated_full_auto_variant_gallery.py").read_text(
        encoding="utf-8"
    )

    assert "subprocess" not in source.casefold()
    assert "popen" not in source.casefold()
    assert "start-process" not in source.casefold()
    assert "ollama" not in source.casefold()
    assert "llama.cpp" not in source.casefold()


def test_source_has_no_db_service_review_approve_table_loop_or_route_imports() -> None:
    source = Path("scripts/build_generated_full_auto_variant_gallery.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "provider_runtime",
        "shim",
        "model_process",
        "api",
        "routes",
        "table_loop",
        "db",
        "database",
        "review_service",
        "approve",
        "fastapi",
        "sqlite",
        "sqlalchemy",
    ):
        assert forbidden not in import_tokens


def _run_gallery(
    output_dir: Path,
    *,
    variants: tuple[str, ...] = VARIANT_SPECS,
) -> dict[str, str | int]:
    args = [
        "--output-dir",
        str(output_dir),
        "--players",
        "3",
        "--max-rounds",
        "2",
    ]
    for spec in variants:
        args.extend(("--variant", spec))
    args.extend(GALLERY_FLAGS)
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run(args, stdout=stdout, stderr=stderr)
    return {
        "code": code,
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
    }


def _artifact_text_without_allowed_boundaries(gallery: GalleryResult) -> str:
    text = "\n".join(
        (
            gallery.index_html,
            gallery.index_md,
            json.dumps(gallery.manifest, ensure_ascii=False, sort_keys=True),
            json.dumps(gallery.smoke, ensure_ascii=False, sort_keys=True),
        )
    )
    replacements = {
        "No table-loop": "table-loop-not-run",
        "table_loop_used": "table-loop-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "review_enqueued": "review-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "canonical_state_mutated": "canonical-boundary-field",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "No real provider": "real-provider-not-used",
        "real_provider_touched": "real-provider-boundary-field",
        "not_authoritative": "not-authoritative-field",
        "Requires human review for handoff": "human-review-required-for-handoff",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "behavior memory updated": "behavior-memory-boundary-copy",
    }
    for source, replacement in replacements.items():
        text = text.replace(source, replacement)
    return text
