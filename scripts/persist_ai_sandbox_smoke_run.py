from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from coc_runner.application.ai_sandbox_run_persistence import (
    SandboxRunPersistenceError,
    build_sandbox_run_record_from_artifact,
)
from coc_runner.infrastructure.ai_sandbox_run_persistence_sqlite import (
    DEFAULT_SANDBOX_RUN_INDEX_DB_PATH,
    list_sandbox_run_records,
    persist_sandbox_run_record,
    validate_dev_sandbox_db_path,
)


REQUIRED_ACK_FLAGS = {
    "sandbox_only_ack": "--sandbox-only-ack",
    "dev_db_only_ack": "--dev-db-only-ack",
    "no_raw_provider_body": "--no-raw-provider-body",
    "no_review_enqueue": "--no-review-enqueue",
    "no_canonical_mutation": "--no-canonical-mutation",
    "no_table_loop": "--no-table-loop",
    "no_behavior_memory": "--no-behavior-memory",
}

REPORT_JSON_NAME = "ai-sandbox-run-persistence-report.json"
REPORT_MD_NAME = "ai-sandbox-run-persistence-report.md"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Dev-only persistence helper for sanitized AI Sandbox smoke run "
            "metadata. It writes a sandbox run index DB only; it does not touch "
            "canonical state, production table-loop, review, or raw provider bodies."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--run-json", required=True)
    parser.add_argument("--db-path", default=str(DEFAULT_SANDBOX_RUN_INDEX_DB_PATH))
    parser.add_argument("--artifact-report-html")
    parser.add_argument("--artifact-replay-viewer")
    parser.add_argument("--artifact-preview-md")
    parser.add_argument("--output-dir")
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--dev-db-only-ack", action="store_true")
    parser.add_argument("--no-raw-provider-body", action="store_true")
    parser.add_argument("--no-review-enqueue", action="store_true")
    parser.add_argument("--no-canonical-mutation", action="store_true")
    parser.add_argument("--no-table-loop", action="store_true")
    parser.add_argument("--no-behavior-memory", action="store_true")
    return parser


def run(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    output = stdout or sys.stdout
    errors = stderr or sys.stderr

    missing_ack = _missing_required_ack(args)
    if missing_ack:
        _write_json(
            errors,
            {
                "ok": False,
                "error": {
                    "code": "ai_sandbox_run_persistence_missing_ack",
                    "message": f"Missing required acknowledgement: {missing_ack}",
                    "field": missing_ack,
                },
            },
        )
        return 2

    try:
        db_path = validate_dev_sandbox_db_path(args.db_path)
        run_json_path = _validate_input_path(Path(args.run_json), field="run_json")
        run_payload = json.loads(run_json_path.read_text(encoding="utf-8"))
        artifact_paths = {
            "run_json": str(run_json_path),
            "preview_md": str(args.artifact_preview_md or ""),
            "report_html": str(args.artifact_report_html or ""),
            "replay_viewer": str(args.artifact_replay_viewer or ""),
        }
        record = build_sandbox_run_record_from_artifact(run_payload, artifact_paths)
        persist_result = persist_sandbox_run_record(db_path, record)
        listed_records = list_sandbox_run_records(db_path, limit=20)
    except (
        OSError,
        json.JSONDecodeError,
        SandboxRunPersistenceError,
        ValueError,
    ) as exc:
        _write_json(
            errors,
            {
                "ok": False,
                "error": {
                    "code": "ai_sandbox_run_persistence_failed",
                    "message": str(exc),
                    "field": "run_json",
                },
                "db_written": False,
                "canonical_state_mutated": False,
                "review_enqueued": False,
                "table_loop_used": False,
                "behavior_memory_updated": False,
            },
        )
        return 2

    report_dir = Path(args.output_dir) if args.output_dir else db_path.parent
    report_dir.mkdir(parents=True, exist_ok=True)
    json_report_path = report_dir / REPORT_JSON_NAME
    md_report_path = report_dir / REPORT_MD_NAME
    report_payload = {
        "ok": True,
        "db_written": True,
        "db_path": str(db_path),
        "record_inserted": persist_result.record_inserted,
        "existing_record": persist_result.existing_record,
        "row_id": persist_result.row_id,
        "run_fingerprint": record.run_fingerprint,
        "records_listed": len(listed_records),
        "latest_records": [summary.__dict__ for summary in listed_records],
        "report_json_path": str(json_report_path),
        "report_md_path": str(md_report_path),
        "raw_provider_body_persisted": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "production_db_touched": False,
        "sanitized_summary_json": record.sanitized_summary_json,
    }
    json_report_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_report_path.write_text(_render_markdown(report_payload), encoding="utf-8")
    _write_json(output, report_payload)
    return 0


def main() -> int:
    return run()


def _missing_required_ack(args: argparse.Namespace) -> str | None:
    for attr, flag in REQUIRED_ACK_FLAGS.items():
        if not bool(getattr(args, attr)):
            return flag
    return None


def _validate_input_path(path: Path, *, field: str) -> Path:
    normalized = str(path).replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized:
        raise ValueError(f"{field} cannot reference production DB path")
    if ".." in path.parts:
        raise ValueError(f"{field} cannot use path traversal")
    if not path.exists() or not path.is_file():
        raise ValueError(f"{field} is missing")
    return path


def _render_markdown(payload: Mapping[str, Any]) -> str:
    return "\n".join(
        (
            "# AI Sandbox Run Persistence Report",
            "",
            "- dev-only sandbox run index",
            f"- db_written: `{str(bool(payload.get('db_written'))).lower()}`",
            f"- db_path: `{payload.get('db_path')}`",
            f"- record_inserted: `{str(bool(payload.get('record_inserted'))).lower()}`",
            f"- existing_record: `{str(bool(payload.get('existing_record'))).lower()}`",
            f"- run_fingerprint: `{payload.get('run_fingerprint')}`",
            f"- records_listed: `{payload.get('records_listed')}`",
            "- raw_provider_body_persisted=false",
            "- canonical_state_mutated=false",
            "- review_enqueued=false",
            "- table_loop_used=false",
            "- behavior_memory_updated=false",
            "- production_db_touched=false",
            "",
        )
    )


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
