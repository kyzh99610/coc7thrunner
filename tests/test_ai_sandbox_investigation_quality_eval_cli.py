from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from scripts.evaluate_ai_sandbox_investigation_quality import run


def test_cli_writes_json_report(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")
    output_dir = tmp_path / "phase54a"

    result = _run_cli(output_dir, source)

    assert result == 0
    assert (output_dir / "ai-sandbox-investigation-quality-eval.json").exists()


def test_cli_writes_markdown_report(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")
    output_dir = tmp_path / "phase54a"

    _run_cli(output_dir, source)

    assert (output_dir / "ai-sandbox-investigation-quality-eval.md").exists()


def test_cli_markdown_contains_required_headings(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")
    output_dir = tmp_path / "phase54a"

    _run_cli(output_dir, source)
    markdown = (
        output_dir / "ai-sandbox-investigation-quality-eval.md"
    ).read_text(encoding="utf-8")

    assert "AI Sandbox Investigation Quality Evaluation" in markdown
    assert "AI 沙盒调查质量评估" in markdown
    assert "Clue thread coherence" in markdown
    assert "线索线一致性" in markdown
    assert "NPC claim continuity" in markdown
    assert "NPC 说法连续性" in markdown
    assert "Possible contradiction plausibility" in markdown
    assert "可能矛盾可信度" in markdown
    assert "Next priority follow-through" in markdown
    assert "下一调查优先级承接" in markdown
    assert "Variant style fit" in markdown
    assert "变体风格匹配" in markdown
    assert "Recommended next phase" in markdown


def test_cli_markdown_contains_safety_boundaries(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")
    output_dir = tmp_path / "phase54a"

    _run_cli(output_dir, source)
    markdown = (
        output_dir / "ai-sandbox-investigation-quality-eval.md"
    ).read_text(encoding="utf-8")

    assert "No production DB" in markdown
    assert "No canonical mutation" in markdown
    assert "No review enqueue" in markdown
    assert "No table-loop" in markdown
    assert "No behavior memory update" in markdown


def test_cli_json_contains_required_fields(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")
    output_dir = tmp_path / "phase54a"

    _run_cli(output_dir, source)
    payload = json.loads(
        (output_dir / "ai-sandbox-investigation-quality-eval.json").read_text(
            encoding="utf-8"
        )
    )

    assert payload["eval_id"] == "phase54a-investigation-quality-eval"
    assert payload["run_count"] == 1
    assert payload["variant_count"] == 3
    assert payload["overall_investigation_quality_label"] == "good-demo-continuity"
    assert payload["raw_provider_body_persisted"] is False
    assert payload["production_db_touched"] is False
    assert payload["canonical_state_mutated"] is False
    assert payload["review_enqueued"] is False
    assert payload["table_loop_used"] is False
    assert payload["behavior_memory_updated"] is False


def test_cli_rejects_missing_ack_without_provider_call(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")
    output_dir = tmp_path / "phase54a"
    stream = io.StringIO()

    result = run(
        [
            "--output-dir",
            str(output_dir),
            "--source-run-dir",
            str(source),
            "--sandbox-only-ack",
        ],
        stdout=stream,
    )

    assert result == 2
    payload = json.loads(stream.getvalue())
    assert payload["error"].startswith("missing_ack")
    assert payload["raw_provider_body_persisted"] is False


def test_cli_artifacts_avoid_forbidden_markers(tmp_path: Path) -> None:
    source = _write_source_run(tmp_path, "run-01")
    output_dir = tmp_path / "phase54a"

    _run_cli(output_dir, source)
    combined = "\n".join(
        path.read_text(encoding="utf-8")
        for path in output_dir.iterdir()
        if path.suffix in {".json", ".md"}
    )

    for marker in (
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
        assert marker not in combined


def test_cli_source_does_not_import_provider_or_process_manager() -> None:
    source = Path("scripts/evaluate_ai_sandbox_investigation_quality.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line.strip()
        for line in source.splitlines()
        if line.strip().startswith(("import ", "from "))
    )

    assert "requests" not in import_lines
    assert "httpx" not in import_lines
    assert "subprocess" not in import_lines
    assert "provider" not in import_lines


def test_cli_source_does_not_import_production_services() -> None:
    source = Path("scripts/evaluate_ai_sandbox_investigation_quality.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line.strip()
        for line in source.splitlines()
        if line.strip().startswith(("import ", "from "))
    )

    assert "database" not in import_lines
    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "table_loop" not in import_lines


def _run_cli(output_dir: Path, source: Path) -> int:
    return run(
        [
            "--output-dir",
            str(output_dir),
            "--source-run-dir",
            str(source),
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--read-only-ack",
            "--no-provider-call",
            "--no-db-write",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
            "--no-behavior-memory",
        ],
        stdout=io.StringIO(),
    )


def _write_source_run(tmp_path: Path, run_name: str) -> Path:
    source = tmp_path / run_name
    source.mkdir(parents=True, exist_ok=True)
    (source / "ai-sandbox-real-provider-cyber-cricket-launcher-status.json").write_text(
        json.dumps({"launcher_completed": True}, ensure_ascii=False),
        encoding="utf-8",
    )
    (source / "ai-sandbox-real-provider-gameplay-depth-eval.json").write_text(
        json.dumps({"gameplay_eval_completed": True}, ensure_ascii=False),
        encoding="utf-8",
    )
    for variant in ("fog-hotel", "locked-museum", "midnight-train"):
        variant_dir = source / variant
        variant_dir.mkdir()
        (variant_dir / "generated-provider-full-auto-real-provider-manual-smoke-run.json").write_text(
            json.dumps(_run_payload(variant), ensure_ascii=False),
            encoding="utf-8",
        )
    return source


def _run_payload(variant: str) -> dict[str, Any]:
    profile = {
        "fog-hotel": {
            "npc": "hotel witness testimony",
            "clue": "guest ledger room evidence",
            "question": "Which witness claim, guest ledger entry, or room evidence should be checked next?",
            "contradiction": "Possible contradiction between witness testimony, guest ledger, or room evidence.",
            "priority": "Advance one witness, ledger, or room-evidence question before adding new fog pressure.",
        },
        "locked-museum": {
            "npc": "museum guard archive security claim",
            "clue": "archive object exhibit evidence security log",
            "question": "Which archive, exhibit, security log, or mechanism should be tested next?",
            "contradiction": "Possible contradiction between exhibit evidence and archive/security records.",
            "priority": "Advance one evidence-chain archive clue before introducing a new exhibit beat.",
        },
        "midnight-train": {
            "npc": "passenger conductor claim",
            "clue": "ticket carriage timetable passenger danger",
            "question": "Which passenger, carriage, ticket, or timetable pressure should be advanced next?",
            "contradiction": "Possible contradiction between passenger claim, ticket, carriage movement, or timetable.",
            "priority": "Advance one passenger or carriage thread before the deadline pressure resets.",
        },
    }[variant]
    return {
        "variant": variant,
        "ledger_context_included": True,
        "ledger_public_safe": True,
        "ledger_updates_by_round": [
            {"round_index": 1},
            {"round_index": 2},
            {"round_index": 3},
        ],
        "action_semantics_summary": {"action_repetition_count": 0},
        "investigation_continuity_ledger": {
            "ledger_public_safe": True,
            "public_facts": [_item("public_fact", profile["clue"], 1)],
            "npc_claims": [_item("npc_claim", profile["npc"], 1)],
            "clue_threads": [
                _item("clue_thread", profile["clue"], 1, related_clue=profile["clue"]),
                _item("clue_thread", profile["clue"], 2, related_clue=profile["clue"]),
            ],
            "open_questions": [_item("open_question", profile["question"], 2)],
            "suspected_contradictions": [
                _item(
                    "possible_contradiction",
                    profile["contradiction"],
                    2,
                    related_npc=profile["npc"],
                    related_clue=profile["clue"],
                )
            ],
            "location_threads": [_item("location_thread", profile["clue"], 2)],
            "pressure_threads": [_item("pressure_thread", profile["priority"], 3)],
            "next_investigation_priorities": [
                _item("next_priority", profile["priority"], 3, related_clue=profile["clue"])
            ],
            "last_round_summary": profile["priority"],
        },
        "raw_provider_body_persisted": False,
    }


def _item(
    item_type: str,
    summary: str,
    source_round: int,
    *,
    related_npc: str = "",
    related_clue: str = "",
) -> dict[str, Any]:
    return {
        "item_type": item_type,
        "summary": summary,
        "summary_zh": summary,
        "source_round": source_round,
        "source_actor_id": "investigator-1",
        "related_npc": related_npc,
        "related_clue": related_clue,
        "public_safe": True,
        "not_authoritative": True,
    }
