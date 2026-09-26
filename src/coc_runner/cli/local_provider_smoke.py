from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable, Sequence, TextIO

from coc_runner.application.ai_turn_loop_service import (
    AiTableRole,
    AiTurnMode,
    LocalAiProviderSettings,
    LocalHttpClient,
    LocalProviderConfigurationError,
    LocalhostHttpClient,
    SupervisedAiTurnLoopService,
    create_manual_local_provider_agent,
    describe_local_provider_status,
    validate_local_provider_base_url,
)
from coc_runner.application.session_service import SessionService
from coc_runner.config import DEFAULT_LOCAL_DB_URL
from coc_runner.domain.models import LanguagePreference
from coc_runner.infrastructure.database import Database
from coc_runner.infrastructure.knowledge_repositories import SqlAlchemyKnowledgeRepository
from coc_runner.infrastructure.repositories import SqlAlchemySessionRepository


JsonObject = dict[str, Any]
DEFAULT_DB_URL = DEFAULT_LOCAL_DB_URL


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Manual localhost-only supervised AI dry-run smoke. "
            "This command never enqueues review items or approves drafts."
        )
    )
    parser.add_argument("--db-url", default=DEFAULT_DB_URL)
    parser.add_argument("--session-id")
    parser.add_argument("--role")
    parser.add_argument("--actor-id")
    parser.add_argument("--investigator-id")
    parser.add_argument("--base-url")
    parser.add_argument("--endpoint-path", default="/generate")
    parser.add_argument("--timeout-seconds", type=float, default=5.0)
    parser.add_argument("--expected-state-version", type=int)
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--print-status", action="store_true")
    return parser


def run_manual_local_provider_smoke(
    argv: Sequence[str] | None = None,
    *,
    session_service_factory: Callable[[str], SessionService] | None = None,
    http_client_factory: Callable[[], LocalHttpClient] | None = None,
    stdout: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    actor_id = args.actor_id or args.investigator_id
    settings = LocalAiProviderSettings(
        enabled=True,
        base_url=args.base_url,
        provider_name="local_mock",
        endpoint_path=args.endpoint_path,
        timeout_seconds=args.timeout_seconds,
        allow_network=args.allow_network,
    )

    validation_error = _validate_args(args=args, actor_id=actor_id, settings=settings)
    if validation_error is not None:
        _write_json(output, validation_error)
        return 2

    try:
        validate_local_provider_base_url(settings)
        http_client = (
            http_client_factory() if http_client_factory is not None else LocalhostHttpClient()
        )
        agent = create_manual_local_provider_agent(
            settings=settings,
            http_client=http_client,
        )
        service = (
            session_service_factory(args.db_url)
            if session_service_factory is not None
            else _build_session_service(args.db_url)
        )
        result = SupervisedAiTurnLoopService(service).run_one_step(
            args.session_id,
            role=AiTableRole(args.role.strip().lower()),
            actor_id=actor_id,
            agent=agent,
            mode=AiTurnMode.DRY_RUN,
            expected_state_version=args.expected_state_version,
        )
    except LocalProviderConfigurationError as exc:
        _write_json(
            output,
            _error_payload(
                code=exc.code,
                message=exc.message,
                field=exc.field,
                args=args,
                actor_id=actor_id,
                settings=settings,
            ),
        )
        return 2
    except LookupError as exc:
        _write_json(
            output,
            _error_payload(
                code="session_not_found",
                message=str(exc),
                field="session_id",
                args=args,
                actor_id=actor_id,
                settings=settings,
            ),
        )
        return 2

    payload = _result_payload(
        result=result,
        settings=settings,
    )
    _write_json(output, payload)
    return 0 if payload["ok"] is True else 1


def main(argv: Sequence[str] | None = None) -> int:
    return run_manual_local_provider_smoke(argv)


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
    settings: LocalAiProviderSettings,
) -> JsonObject | None:
    if not args.allow_network:
        return _error_payload(
            code="manual_local_provider_allow_network_required",
            message="Manual localhost smoke requires explicit --allow-network.",
            field="allow_network",
            args=args,
            actor_id=actor_id,
            settings=settings,
        )
    if not args.session_id:
        return _error_payload(
            code="manual_local_provider_session_required",
            message="--session-id is required.",
            field="session_id",
            args=args,
            actor_id=actor_id,
            settings=settings,
        )
    if not args.base_url:
        return _error_payload(
            code="local_provider_base_url_required",
            message="--base-url is required.",
            field="base_url",
            args=args,
            actor_id=actor_id,
            settings=settings,
        )
    if args.timeout_seconds is None or args.timeout_seconds <= 0:
        return _error_payload(
            code="manual_local_provider_timeout_invalid",
            message="--timeout-seconds must be greater than zero.",
            field="timeout_seconds",
            args=args,
            actor_id=actor_id,
            settings=settings,
        )
    normalized_role = (args.role or "").strip().lower()
    if normalized_role not in {AiTableRole.KEEPER.value, AiTableRole.PLAYER.value}:
        return _error_payload(
            code="manual_local_provider_role_invalid",
            message="--role must be keeper or player.",
            field="role",
            args=args,
            actor_id=actor_id,
            settings=settings,
        )
    if normalized_role == AiTableRole.PLAYER.value and not actor_id:
        return _error_payload(
            code="manual_local_provider_actor_required",
            message="--actor-id or --investigator-id is required for player smoke.",
            field="actor_id",
            args=args,
            actor_id=actor_id,
            settings=settings,
        )
    return None


def _result_payload(
    *,
    result,
    settings: LocalAiProviderSettings,
) -> JsonObject:
    provider_status = describe_local_provider_status(
        settings,
        live_client_configured=True,
    )
    return {
        "ok": (
            result.validation.is_valid
            and result.trace.result_status == "dry_run_valid"
            and result.draft_action_id is None
            and result.canonical_state_mutated is False
        ),
        "session_id": result.trace.session_id,
        "role": result.trace.role.value,
        "actor_id": result.trace.actor_id,
        "mode": AiTurnMode.DRY_RUN.value,
        "provider_status": provider_status,
        "state_version_before": result.state_version_before,
        "state_version_after": result.state_version_after,
        "canonical_state_mutated": result.canonical_state_mutated,
        "proposal": {
            "kind": result.proposal.proposal_kind,
            "summary": result.proposal.summary,
            "fingerprint": result.proposal.fingerprint,
        },
        "validation": result.validation.to_payload(),
        "trace": {
            "result_status": result.trace.result_status,
            "context_fingerprint": result.trace.context_fingerprint,
            "proposal_fingerprint": result.trace.proposal_fingerprint,
            "validation_error_codes": list(result.trace.validation_error_codes),
            "stale_context": result.trace.stale_context,
            "version_consistency": result.trace.version_consistency,
        },
        "provider_error": (
            result.provider_error.to_payload()
            if result.provider_error is not None
            else None
        ),
    }


def _error_payload(
    *,
    code: str,
    message: str,
    field: str,
    args: argparse.Namespace,
    actor_id: str | None,
    settings: LocalAiProviderSettings,
) -> JsonObject:
    return {
        "ok": False,
        "code": code,
        "message": message,
        "field": field,
        "session_id": args.session_id,
        "role": args.role,
        "actor_id": actor_id,
        "mode": AiTurnMode.DRY_RUN.value,
        "provider_status": describe_local_provider_status(
            settings,
            live_client_configured=False,
        ),
    }


def _write_json(output: TextIO, payload: JsonObject) -> None:
    output.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    output.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
