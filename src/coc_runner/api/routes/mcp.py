"""The rules toolbox for other programs on this computer."""
from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from coc_runner.toolbox.mcp import LONGEST_MESSAGE, MCP_PATH, reply
from coc_runner.toolbox.skills import NAMES

router = APIRouter(include_in_schema=False)


@router.post(MCP_PATH)
@router.post(MCP_PATH + "/{seat}")
async def call(request: Request, seat: str = "") -> Response:
    if seat and seat not in NAMES.values():
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": f"Here are: {', '.join(NAMES.values())}"}}, status_code=404)
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > LONGEST_MESSAGE:
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Too long"}}, status_code=413)
    try:
        message = json.loads(body)
    except (ValueError, RecursionError):
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}, status_code=400)
    answer = reply(message, seat=seat, headers=request.headers)
    return Response(status_code=answer.status) if answer.body is None else JSONResponse(answer.body, status_code=answer.status)
