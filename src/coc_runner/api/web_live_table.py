"""What the browser needs to keep an open page in step with the table (see ``static/table.js``)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from time import monotonic
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from coc_runner.api.dependencies import get_session_service
from coc_runner.api.web_app_layout import LiveTable
from coc_runner.api.web_navigation import session_path
from coc_runner.application.session_service import SessionService
from coc_runner.domain.clue_discovery import KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
from coc_runner.domain.npc_dialogue import KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE
from coc_runner.domain.player_declaration import is_keeper_declaration_author
from coc_runner.domain.table_talk import TABLE_TALK
from coc_runner.domain.turn_evidence import (
    KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE, KEEPER_NARRATION_ACTION_TYPE,
    KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE, KEEPER_SCENE_TRANSITION_ACTION_TYPE,
)


LOOK_EVERY_SECONDS = 0.25
_SPOKEN_ACTION_TYPES = frozenset({
    KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE, KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE,
    KEEPER_NARRATION_ACTION_TYPE, KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
    KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE, KEEPER_SCENE_TRANSITION_ACTION_TYPE,
})

router = APIRouter()


def is_keeper_speech(event: Mapping[str, Any]) -> bool:
    """True for words the Keeper told the players, as opposed to requests and bookkeeping."""
    if not is_keeper_declaration_author(
        actor_id=str(event.get("actor_id") or ""), actor_type=str(event.get("actor_type") or ""),
    ):
        return False
    return event.get("event_type") == "reviewed_action" or (
        event.get("event_type") == "manual_action"
        and (event.get("structured_payload") or {}).get("type") in _SPOKEN_ACTION_TYPES
    )


def keeper_table(snapshot: Mapping[str, Any]) -> LiveTable:
    session_id = str(snapshot["session_id"])
    turn = snapshot.get("player_turn_status") or {}
    names = {str(p["actor_id"]): str(p["display_name"]) for p in snapshot.get("participants") or []}
    news = [
        (f"action:{action['action_id']}", f"{names.get(str(action['actor_id']), '调查员')} 交了行动")
        for action in turn.get("pending_actions") or []
    ]
    pending = {str(action["action_id"]) for action in turn.get("pending_actions") or []}
    for receipt in turn.get("rule_check_receipts") or []:
        source = (receipt.get("structured_action") or {}).get("source_player_action_id")
        if source in pending:
            news.append((f"roll:{receipt['action_id']}", f"{names.get(str(receipt.get('actor_id')), '调查员')} 掷完了"))
    for actor_id, attendance in (snapshot.get("participant_attendance") or {}).items():
        if attendance.get("return_requested_at"):
            news.append((f"return:{actor_id}:{attendance['return_requested_at']}", f"{names.get(actor_id, '调查员')} 想回来"))
    news += [(f"talk:{event['event_id']}", str(event.get("text") or "")[:60]) for event in (snapshot.get("timeline") or [])[-3:]
             if (event.get("structured_payload") or {}).get("control_type") == TABLE_TALK and str(event.get("actor_id")) in names]
    return LiveTable(
        changes_href=session_path(session_id, "changes"), version=int(snapshot["state_version"]),
        rejoin_href=session_path(session_id, "join"), news=news,
    )


def player_table(
    session_id: str, viewer_id: str, view: Mapping[str, Any], *, requested: Sequence[tuple[str, str]] = (),
) -> LiveTable:
    """``requested`` lists what is waiting for this player, as (stable id, short text)."""
    spoken = next((
        event for event in reversed(view.get("visible_events") or [])
        if is_keeper_speech(event)), None)
    news = [(f"said:{spoken['event_id']}", "主持人说话了")] if spoken else []
    return LiveTable(
        changes_href=session_path(session_id, "investigator", viewer_id, "changes"), version=int(view["state_version"]),
        rejoin_href=session_path(session_id, "join"), news=[*news, *requested],
    )


async def wait_for_change(request: Request, read_version: Callable[[], int | None], since: int, wait: float) -> JSONResponse:
    deadline = monotonic() + wait
    while True:
        version = await run_in_threadpool(read_version)
        if version is None:
            return JSONResponse({"message": "没有这个团。"}, status_code=404)
        if version != since or monotonic() >= deadline or await request.is_disconnected():
            return JSONResponse({"version": version}, headers={"Cache-Control": "no-store"})
        await asyncio.sleep(LOOK_EVERY_SECONDS)


# Two addresses, one answer: the role check reads who may ask from the path.
@router.get("/app/sessions/{session_id}/changes", include_in_schema=False)
@router.get("/app/sessions/{session_id}/investigator/{viewer_id}/changes", include_in_schema=False)
async def table_changes(
    session_id: str, request: Request,
    since: int = Query(default=0, ge=0), wait: float = Query(default=0, ge=0, le=20),
    service: SessionService = Depends(get_session_service),
) -> JSONResponse:
    """Answer as soon as the table has moved past ``since``, or after ``wait`` seconds."""
    return await wait_for_change(request, lambda: service.state_version_of(session_id), since, wait)


class InPlaceRedirectMiddleware:
    """Hand redirects to ``table.js`` as an address, so it keeps the #anchor that fetch() drops."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or (b"x-coc-table", b"1") not in scope["headers"]:
            await self.app(scope, receive, send)
            return

        async def send_in_place(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] in {301, 302, 303, 307, 308}:
                headers = [
                    (b"x-coc-location" if name.lower() == b"location" else name, value)
                    for name, value in message["headers"] if name.lower() != b"content-length"
                ]
                message = {**message, "status": 204, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_in_place)
