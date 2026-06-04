from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from coc_runner.application.ai_sandbox_investigation_quality_eval import (
    evaluate_investigation_quality,
    write_investigation_quality_reports,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Read existing AI Sandbox cyber-cricket artifacts and evaluate "
            "public-safe investigation continuity quality. This dev-only CLI "
            "does not call providers, write DBs, enqueue review, mutate "
            "canonical state, use table-loop, or update behavior memory."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--source-run-dir", action="append", required=True)
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--artifact-only-ack", action="store_true")
    parser.add_argument("--read-only-ack", action="store_true")
    parser.add_argument("--no-provider-call", action="store_true")
    parser.add_argument("--no-db-write", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-behavior-memory", action="store_true")
    return parser


def run(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    output_dir = Path(str(args.output_dir))
    source_dirs = tuple(Path(str(item)) for item in args.source_run_dir)
    invalid = _validate_args(args, output_dir, source_dirs)
    if invalid:
        payload = _skip_payload(source_dirs, invalid)
    else:
        payload = evaluate_investigation_quality(source_dirs)
    payload = write_investigation_quality_reports(output_dir, payload)
    stream = stdout or sys.stdout
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")
    return 0 if payload.get("ok") else 2


def main() -> int:
    return run()


def _validate_args(
    args: argparse.Namespace,
    output_dir: Path,
    source_dirs: Sequence[Path],
) -> str:
    if _path_mentions_production_db(output_dir):
        return "output_path_must_not_target_production_db"
    if ".." in output_dir.parts:
        return "output_traversal_rejected"
    required_flags = {
        "sandbox_only_ack": bool(args.sandbox_only_ack),
        "artifact_only_ack": bool(args.artifact_only_ack),
        "read_only_ack": bool(args.read_only_ack),
        "no_provider_call": bool(args.no_provider_call),
        "no_db_write": bool(args.no_db_write),
        "no_review_enqueue": bool(args.no_review_enqueue),
        "no_canonical_mutation": bool(args.no_canonical_mutation),
        "no_table_loop": bool(args.no_table_loop),
        "no_behavior_memory": bool(args.no_behavior_memory),
    }
    for key, value in required_flags.items():
        if not value:
            return f"missing_ack:{key}"
    if not source_dirs:
        return "missing_source_run_dir"
    for source_dir in source_dirs:
        if _path_mentions_production_db(source_dir):
            return "source_path_must_not_target_production_db"
    return ""


def _skip_payload(source_dirs: Sequence[Path], error: str) -> dict[str, object]:
    return {
        "ok": False,
        "eval_id": "phase54a-investigation-quality-eval",
        "error": error,
        "source_artifact_dirs": [str(path) for path in source_dirs],
        "run_count": 0,
        "variant_count": 0,
        "overall_investigation_quality_score": 0,
        "overall_investigation_quality_label": "thin-continuity",
        "variant_quality_results": [],
        "metrics_summary": {},
        "recommended_next_phase": "Phase54B: ledger content consistency hardening",
        "raw_provider_body_persisted": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
    }


def _path_mentions_production_db(path: Path) -> bool:
    normalized = str(path).replace("/", "\\").casefold()
    return "data\\coc_runner.db" in normalized


if __name__ == "__main__":
    raise SystemExit(main())
