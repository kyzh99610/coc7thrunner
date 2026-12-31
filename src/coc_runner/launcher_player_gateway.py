from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, replace
from hashlib import file_digest
from pathlib import Path
import sqlite3
from typing import Callable

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess, valid_session_id
from coc_runner.application.session_continuity import (
    continuity_campaign_id, continuity_sequence_number, deterministic_follow_up_session_id,
)
from coc_runner.domain.errors import StoredSessionUnreadable
from coc_runner.domain.models import ParticipantKind, SessionState, SessionStatus
from coc_runner.infrastructure.stored_session_payload import read_stored_session
from coc_runner.lan_player_runtime import validate_player_tls
from coc_runner.windows_player_network import require_windows_private_player_network

@dataclass(frozen=True, slots=True)
class PlayerGatewaySelection:
    access: LanInvestigatorAccess
    certificate: Path
    key: Path
    certificate_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class PlayerGatewayHandoff:
    next_gateway: PlayerGatewaySelection
    source_title: str
    next_title: str
    source_version: int
    next_version: int
    previous_browser_join_allowed: bool


def _read_protected_case(conn: sqlite3.Connection, session_id: str) -> SessionState | None:
    saved = conn.execute(
        "SELECT s.session_json,s.current_version,s.status,s.language_preference FROM sessions s "
        "JOIN session_role_access r ON r.session_id=s.session_id WHERE s.session_id=?",
        (session_id,),
    ).fetchone()
    if saved is None:
        return None
    payload, version, status, language = saved
    return read_stored_session(payload, session_id=session_id, state_version=version, header=(status, language))


def plan_player_gateway_handoff(database: Path, current: PlayerGatewaySelection) -> PlayerGatewayHandoff:
    """Only plan the same endpoint for the current case's direct, saved successor."""
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
            conn.execute("BEGIN")
            source = _read_protected_case(conn, current.access.session_id)
            if source is None or source.status != SessionStatus.COMPLETED or source.scenario_resolution is None:
                raise ValueError("这一场还没结束。先在主持台确认结局。")
            next_case = _read_protected_case(conn, deterministic_follow_up_session_id(source))
    except (OSError, sqlite3.DatabaseError, StoredSessionUnreadable):
        raise ValueError("存档读不出来，没有换。") from None
    link = next_case.continuity if next_case else None
    if (next_case is None or next_case.status == SessionStatus.COMPLETED or link is None
            or next_case.keeper_id != source.keeper_id
            or link.previous_session_id != source.session_id
            or link.previous_session_version != source.state_version
            or link.previous_resolution_id != source.scenario_resolution.resolution_id
            or link.campaign_id != continuity_campaign_id(source)
            or link.sequence_number != continuity_sequence_number(source)
            or not any(p.kind == ParticipantKind.HUMAN for p in next_case.participants)):
        raise ValueError("还没有下一场。先在主持台把它开好。")
    access = replace(current.access, session_id=next_case.session_id)
    return PlayerGatewayHandoff(
        replace(current, access=access), source.scenario.title, next_case.scenario.title,
        source.state_version, next_case.state_version, link.previous_browser_join_allowed,
    )


def record_player_gateway_certificate(selection: PlayerGatewaySelection) -> PlayerGatewaySelection:
    with selection.certificate.open("rb") as certificate:
        fingerprint = file_digest(certificate, "sha256").hexdigest()
    if selection.certificate_sha256 is not None and selection.certificate_sha256 != fingerprint:
        raise ValueError("证书文件变了。关掉入口，再重新开放。")
    return replace(selection, certificate_sha256=fingerprint)


def _validate_handoff_endpoint(selection: PlayerGatewaySelection) -> None:
    require_windows_private_player_network(selection.access.host)
    validate_player_tls(selection.certificate, selection.key, host=selection.access.host)
    if selection.certificate_sha256 is None:
        raise ValueError("证书对不上。关掉入口，再重新开放。")
    record_player_gateway_certificate(selection)


def handoff_player_gateway(
    database: Path,
    current: PlayerGatewaySelection,
    *,
    confirm: Callable[[PlayerGatewayHandoff], bool],
    still_current: Callable[[], bool],
    stop: Callable[[], None],
    start: Callable[[PlayerGatewaySelection], None],
) -> bool:
    if not still_current():
        raise ValueError("玩家入口还没开好，等一下再换。")
    plan = plan_player_gateway_handoff(database, current)
    _validate_handoff_endpoint(current)
    if not confirm(plan):
        return False
    if not still_current() or plan_player_gateway_handoff(database, current) != plan:
        raise ValueError("你确认的时候情况变了，没有换。再试一次。")
    _validate_handoff_endpoint(current)
    # Release the old listener before the one-case successor listener is started.
    stop()
    start(plan.next_gateway)
    return True


def playable_protected_sessions(database: Path) -> tuple[tuple[str, str], ...]:
    if not database.is_file():
        return ()
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        rows = conn.execute(
            "SELECT s.session_id, s.session_json FROM sessions s "
            "JOIN session_role_access r ON r.session_id = s.session_id "
            "ORDER BY s.updated_at DESC, s.session_id DESC LIMIT 200"
        ).fetchall()
    choices = []
    for sid, payload in rows:
        try:
            session = SessionState.model_validate_json(payload)
        except ValueError:
            continue
        if valid_session_id(sid) and session.status.value != "completed" and any(p.kind == "human" for p in session.participants):
            choices.append((sid, session.scenario.title))
    return tuple(choices)
