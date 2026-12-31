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
from coc_runner.dnd.models import Table
from coc_runner.dnd.service import StoredTableUnreadable
from coc_runner.domain.errors import StoredSessionUnreadable
from coc_runner.domain.models import ParticipantKind, SessionState, SessionStatus
from coc_runner.infrastructure.dnd_tables import read_table
from coc_runner.infrastructure.packed_text import unpack
from coc_runner.infrastructure.stored_session_payload import read_stored_session
from coc_runner.lan_player_runtime import validate_player_tls
from coc_runner.table_address import is_dnd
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


def _dnd_tables(conn: sqlite3.Connection, where: str, *values: str) -> list[Table]:
    """Newest first, without those that cannot be read. Saves from before D&D have no such table."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dnd_tables'").fetchone():
        return []
    rows = conn.execute("SELECT t.table_id, t.table_json FROM dnd_tables t JOIN session_role_access r ON r.session_id=t.table_id "
                        f"WHERE {where} ORDER BY t.updated_at DESC, t.table_id DESC LIMIT 200", values)
    tables = []
    for table_id, payload in rows:
        try:
            tables.append(read_table(unpack(payload) or "", table_id=table_id))
        except StoredTableUnreadable:
            continue
    return tables


def _plan_dnd_handoff(conn: sqlite3.Connection, current: PlayerGatewaySelection) -> PlayerGatewayHandoff:
    source = next(iter(_dnd_tables(conn, "t.table_id=?", current.access.session_id)), None)
    if source is None:
        raise ValueError("存档读不出来，没有换。")
    if source.status != "ended":
        raise ValueError("这一场还没结束。先在主持台写下结局。")
    following = next((one for one in _dnd_tables(conn, "t.status<>'ended'") if one.came_from == source.table_id), None)
    if following is None:
        raise ValueError("还没有下一场。先在主持台把它开好。")
    return PlayerGatewayHandoff(
        replace(current, access=replace(current.access, session_id=following.table_id)), source.title, following.title,
        source.version, following.version, previous_browser_join_allowed=False,
    )


def plan_player_gateway_handoff(database: Path, current: PlayerGatewaySelection) -> PlayerGatewayHandoff:
    """Only plan the same endpoint for the current case's direct, saved successor."""
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
            conn.execute("BEGIN")
            if is_dnd(current.access.session_id):
                return _plan_dnd_handoff(conn, current)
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
    """The tables of both games that players may still join, the one played last on top."""
    if not database.is_file():
        return ()
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        rows = conn.execute(
            "SELECT s.session_id, s.session_json, s.updated_at FROM sessions s "
            "JOIN session_role_access r ON r.session_id = s.session_id "
            "ORDER BY s.updated_at DESC, s.session_id DESC LIMIT 200"
        ).fetchall()
        dnd = conn.execute(
            "SELECT t.updated_at, t.table_id, t.title FROM dnd_tables t JOIN session_role_access r ON r.session_id = t.table_id "
            "WHERE t.status <> 'ended' ORDER BY t.updated_at DESC, t.table_id DESC LIMIT 200"
        ).fetchall() if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dnd_tables'").fetchone() else []
    choices = [(changed, sid, f"{title}（DnD）") for changed, sid, title in dnd if valid_session_id(sid)]
    for sid, payload, changed in rows:
        try:
            session = SessionState.model_validate_json(payload)
        except ValueError:
            continue
        if valid_session_id(sid) and session.status.value != "completed" and any(p.kind == "human" for p in session.participants):
            choices.append((changed, sid, session.scenario.title))
    return tuple((sid, title) for _, sid, title in sorted(choices, reverse=True))
