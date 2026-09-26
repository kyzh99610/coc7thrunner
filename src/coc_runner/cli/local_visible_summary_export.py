from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable, Sequence, TextIO

from coc_runner.application.ai_provider_contracts import AiTableRole, JsonObject
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.ai_visible_summary_builder import AiVisibleSummaryBuilder
from coc_runner.application.session_service import SessionService
from coc_runner.config import DEFAULT_LOCAL_DB_URL
from coc_runner.domain.models import LanguagePreference
from coc_runner.infrastructure.database import Database
from coc_runner.infrastructure.knowledge_repositories import SqlAlchemyKnowledgeRepository
from coc_runner.infrastructure.repositories import SqlAlchemySessionRepository


DEFAULT_DB_URL = DEFAULT_LOCAL_DB_URL


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Dev-only visible-summary export for manual local-provider dry-run smoke. "
            "This command reads role-scoped context and never calls models or mutates DB state."
        )
    )
    parser.add_argument("--db-url", default=DEFAULT_DB_URL)
    parser.add_argument("--session-id")
    parser.add_argument("--role", choices=("keeper", "player"))
    parser.add_argument("--actor-id")
    parser.add_argument("--investigator-id")
    parser.add_argument("--output")
    parser.add_argument("--expected-state-version", type=int)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--print-metadata", action="store_true")
    return parser


def run_local_visible_summary_export(
    argv: Sequence[str] | None = None,
    *,
    session_service_factory: Callable[[str], SessionService] | None = None,
    stdout: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    actor_id = args.actor_id or args.investigator_id

    validation_error = _validate_args(args=args, actor_id=actor_id)
    if validation_error is not None:
        _write_json(output, validation_error)
        return 2

    output_path = Path(args.output)
    try:
        service = (
            session_service_factory(args.db_url)
            if session_service_factory is not None
            else _build_session_service(args.db_url)
        )
        context = AiTurnContextBuilder(service).build_context(
            args.session_id,
            role=AiTableRole(args.role),
            actor_id=actor_id,
        )
        if (
            args.expected_state_version is not None
            and context.state_version != args.expected_state_version
        ):
            _write_json(
                output,
                _error_payload(
                    code="visible_summary_expected_state_version_mismatch",
                    message="Generated visible summary context state_version does not match --expected-state-version.",
                    field="expected_state_version",
                    args=args,
                    actor_id=actor_id,
                ),
            )
            return 1
        build_result = AiVisibleSummaryBuilder().build_from_context(context)
    except LookupError as exc:
        _write_json(
            output,
            _error_payload(
                code="session_not_found",
                message=str(exc),
                field="session_id",
                args=args,
                actor_id=actor_id,
            ),
        )
        return 2

    if not build_result.is_valid or build_result.summary is None:
        _write_json(
            output,
            {
                "ok": False,
                "code": "visible_summary_build_rejected",
                "message": "Visible summary builder rejected the role-scoped context.",
                "field": None,
                "errors": [error.to_payload() for error in build_result.errors],
                "session_id": args.session_id,
                "role": args.role,
                "actor_id": actor_id,
            },
        )
        return 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(
            build_result.summary.to_prompt_payload(),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ),
        encoding="utf-8",
    )
    payload = {
        "ok": True,
        "session_id": args.session_id,
        "role": build_result.summary.role.value,
        "actor_id": build_result.summary.actor_id,
        "output_path": str(output_path),
        "summary_log_metadata": build_result.summary.to_log_metadata(),
    }
    if args.print_metadata:
        _write_json(output, payload)
    else:
        _write_json(
            output,
            {
                "ok": True,
                "output_path": str(output_path),
                "summary_log_metadata": build_result.summary.to_log_metadata(),
            },
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_local_visible_summary_export(argv)


def _build_session_service(db_url: str) -> SessionService:
    database = Database(db_url)
    database.create_all()
    knowledge_repository = SqlAlchemyKnowledgeRepository(database.session_factory)
    return SessionService(
        SqlAlchemySessionRepository(database.session_factory),
        knowledge_repository=knowledge_repository,
        default_language=LanguagePreference.ZH_CN,
    )


def _validate_args(
    *,
    args: argparse.Namespace,
    actor_id: str | None,
) -> JsonObject | None:
    if not args.session_id:
        return _error_payload(
            code="visible_summary_session_required",
            message="--session-id is required.",
            field="session_id",
            args=args,
            actor_id=actor_id,
        )
    if not args.role:
        return _error_payload(
            code="visible_summary_role_required",
            message="--role is required.",
            field="role",
            args=args,
            actor_id=actor_id,
        )
    if args.role == AiTableRole.PLAYER.value and not actor_id:
        return _error_payload(
            code="visible_summary_actor_required",
            message="--actor-id or --investigator-id is required for player visible-summary export.",
            field="actor_id",
            args=args,
            actor_id=actor_id,
        )
    if not args.output:
        return _error_payload(
            code="visible_summary_output_required",
            message="--output is required.",
            field="output",
            args=args,
            actor_id=actor_id,
        )
    output_path = Path(args.output)
    if output_path.exists() and not args.overwrite:
        return _error_payload(
            code="visible_summary_output_exists",
            message="Output file already exists; pass --overwrite to replace it.",
            field="output",
            args=args,
            actor_id=actor_id,
        )
    return None


def _error_payload(
    *,
    code: str,
    message: str,
    field: str | None,
    args: argparse.Namespace,
    actor_id: str | None,
) -> JsonObject:
    return {
        "ok": False,
        "code": code,
        "message": message,
        "field": field,
        "session_id": args.session_id,
        "role": args.role,
        "actor_id": actor_id,
    }


def _write_json(output: TextIO, payload: JsonObject) -> None:
    output.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    output.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
