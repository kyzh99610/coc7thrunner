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

from coc_runner.application.ai_sandbox_run_index_report import (
    build_sandbox_run_index_report,
    render_sandbox_run_index_html,
    render_sandbox_run_index_markdown,
)
from coc_runner.infrastructure.ai_sandbox_run_persistence_sqlite import (
    DEFAULT_SANDBOX_RUN_INDEX_DB_PATH,
    list_sandbox_run_record_payloads_read_only,
    validate_dev_sandbox_db_path,
)


REQUIRED_ACK_FLAGS = {
    "sandbox_only_ack": "--sandbox-only-ack",
    "dev_db_only_ack": "--dev-db-only-ack",
    "read_only_ack": "--read-only-ack",
    "no_production_db": "--no-production-db",
    "no_review_enqueue": "--no-review-enqueue",
    "no_canonical_mutation": "--no-canonical-mutation",
    "no_table_loop": "--no-table-loop",
    "no_behavior_memory": "--no-behavior-memory",
}

REPORT_JSON_NAME = "ai-sandbox-smoke-run-index-report.json"
REPORT_MD_NAME = "ai-sandbox-smoke-run-index-report.md"
REPORT_HTML_NAME = "ai-sandbox-smoke-run-index-report.html"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Read-only dev report for sanitized AI Sandbox smoke run index "
            "metadata. It does not call providers, write DBs, enqueue review, "
            "mutate canonical state, or invoke table-loop."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--db-path", default=str(DEFAULT_SANDBOX_RUN_INDEX_DB_PATH))
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--sandbox-only-ack", action="store_true")
    parser.add_argument("--dev-db-only-ack", action="store_true")
    parser.add_argument("--read-only-ack", action="store_true")
    parser.add_argument("--no-production-db", action="store_true")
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
                    "code": "ai_sandbox_smoke_run_list_missing_ack",
                    "message": f"Missing required acknowledgement: {missing_ack}",
                    "field": missing_ack,
                },
                "db_written": False,
                "production_db_touched": False,
                "review_enqueued": False,
                "canonical_state_mutated": False,
                "table_loop_used": False,
                "behavior_memory_updated": False,
            },
        )
        return 2

    try:
        db_path = validate_dev_sandbox_db_path(args.db_path)
        _validate_limit(args.limit)
    except ValueError as exc:
        _write_json(
            errors,
            {
                "ok": False,
                "error": {
                    "code": "ai_sandbox_smoke_run_list_failed",
                    "message": str(exc),
                    "field": "db_path",
                },
                "db_written": False,
                "production_db_touched": False,
                "review_enqueued": False,
                "canonical_state_mutated": False,
                "table_loop_used": False,
                "behavior_memory_updated": False,
            },
        )
        return 2

    if db_path.exists():
        records = list_sandbox_run_record_payloads_read_only(
            db_path,
            limit=args.limit,
        )
        read_status = "ok" if records else "empty"
    else:
        records = []
        read_status = "missing_db"

    report = build_sandbox_run_index_report(
        db_path=str(db_path),
        records=records,
        limit=args.limit,
        read_status=read_status,
    )
    report_dir = Path(args.output_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    json_report_path = report_dir / REPORT_JSON_NAME
    md_report_path = report_dir / REPORT_MD_NAME
    html_report_path = report_dir / REPORT_HTML_NAME
    report["ok"] = True
    report["report_json_path"] = str(json_report_path)
    report["report_md_path"] = str(md_report_path)
    report["report_html_path"] = str(html_report_path)
    json_report_path.write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    md_report_path.write_text(
        render_sandbox_run_index_markdown(report),
        encoding="utf-8",
    )
    html_report_path.write_text(
        render_sandbox_run_index_html(report),
        encoding="utf-8",
    )
    _write_json(output, report)
    return 0


def main() -> int:
    return run()


def _missing_required_ack(args: argparse.Namespace) -> str | None:
    for attr, flag in REQUIRED_ACK_FLAGS.items():
        if not bool(getattr(args, attr)):
            return flag
    return None


def _validate_limit(limit: int) -> None:
    if limit < 1 or limit > 200:
        raise ValueError("limit must be between 1 and 200")


def _write_json(stream: TextIO, payload: Mapping[str, Any]) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    stream.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
