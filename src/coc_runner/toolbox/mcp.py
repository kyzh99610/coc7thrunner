"""The toolbox for other programs: the Model Context Protocol, as LM Studio, Claude and others speak it.

Two generations of it are understood: 2026-07-28, in which every request stands alone, and the ones before, which begin with a
handshake. There is nothing to remember between two calls, so the same answer does for both.
https://modelcontextprotocol.io/specification/2026-07-28
"""
from __future__ import annotations

from base64 import b64decode
from binascii import Error as NotBase64
from collections.abc import Mapping
import json
import sys
from typing import Any, BinaryIO, NamedTuple

from coc_runner import __version__
from coc_runner.toolbox.box import TOOLBOX
from coc_runner.toolbox.skills import NAMES, skill
from coc_runner.toolbox.tool import Chair, Rules, Tool

MCP_PATH = "/mcp"
MODERN = "2026-07-28"
HANDSHAKE = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_VERSION_KEY, _SERVER_KEY = "io.modelcontextprotocol/protocolVersion", "io.modelcontextprotocol/serverInfo"
_ABOUT = {"name": "ttrpg-master", "title": "跑团桌", "version": __version__}
_CAN = {"tools": {}, "prompts": {}}
_HARMLESS = {"readOnlyHint": True, "openWorldHint": False}
_LASTS = {"ttlMs": 3_600_000, "cacheScope": "public"}
_PAGE = "rules_page"
LONGEST_MESSAGE = 200_000


class Reply(NamedTuple):
    body: dict[str, Any] | None
    status: int = 200


class Wrong(Exception):
    def __init__(self, code: int, message: str, *, status: int = 200, data: Any = None) -> None:
        super().__init__(message)
        self.code, self.status, self.data = code, status, data


def reply(message: Any, *, seat: str = "", headers: Mapping[str, str] | None = None) -> Reply:
    """``seat``: the name of a skill. Whoever asks there gets the tools of that chair and no others."""
    number = message.get("id") if isinstance(message, Mapping) else None
    try:
        if not isinstance(message, Mapping) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            raise Wrong(-32600, "Invalid Request", status=400)
        method, given = message["method"], message.get("params") or {}
        if not isinstance(given, Mapping):
            raise Wrong(-32602, "params must be an object", status=400)
        if "id" not in message:
            return Reply(None, 202)
        meta = given.get("_meta") if isinstance(given.get("_meta"), Mapping) else {}
        asked = meta.get(_VERSION_KEY)
        modern = asked is not None
        if modern:
            _require_modern(asked, method, given, headers)
        result = _answer(method, given, seat, modern)
        if modern:
            result = {"resultType": "complete", **result, "_meta": {_SERVER_KEY: _ABOUT}}
        return Reply({"jsonrpc": "2.0", "id": number, "result": result})
    except Wrong as exc:
        error = {"code": exc.code, "message": str(exc), **({"data": exc.data} if exc.data is not None else {})}
        return Reply({"jsonrpc": "2.0", "id": number, "error": error}, exc.status)


def _require_modern(asked: Any, method: str, given: Mapping[str, Any], headers: Mapping[str, str] | None) -> None:
    if headers is not None:  # Over HTTP the headers have to say the same as the message.
        named = given.get("name") if method in {"tools/call", "prompts/get"} else None
        for header, value in (("mcp-protocol-version", asked), ("mcp-method", method), ("mcp-name", named)):
            if value is not None and _said(headers.get(header)) != str(value):
                raise Wrong(-32020, f"Header mismatch: {header} does not match the message", status=400)
    if asked != MODERN:
        raise Wrong(-32022, "Unsupported protocol version", status=400, data={"supported": [MODERN, *HANDSHAKE], "requested": str(asked)[:40]})


def _said(value: str | None) -> str | None:
    """A header can only carry plain letters; anything else comes as ``=?base64?…?=``."""
    if value and value.startswith("=?base64?") and value.endswith("?="):
        try:
            return b64decode(value[9:-2], validate=True).decode("utf-8")
        except (NotBase64, UnicodeDecodeError):
            return None
    return value


def _page(seat: str) -> dict[str, Any]:
    which = {} if seat else {"name": {"type": "string", "enum": list(NAMES.values()), "description": "哪一页"}}
    return {"name": _PAGE, "description": "开始主持或扮演之前先读一遍这页规则，照着它来。",
            "inputSchema": {"type": "object", "properties": which, "required": list(which)}, "annotations": _HARMLESS}


def _tools(seat: str) -> list[Tool]:
    rules, chair = _place(seat)
    return TOOLBOX.for_chair(rules, chair)


def _place(seat: str) -> tuple[Rules | None, Chair]:
    return next((place for place, name in NAMES.items() if name == seat), (None, "keeper"))


def _answer(method: str, given: Mapping[str, Any], seat: str, modern: bool) -> dict[str, Any]:
    pages = [seat] if seat else list(NAMES.values())
    told = skill(seat).body if seat else ("跑团用的规则工具：《克苏鲁的呼唤》第七版（coc_ 开头）和《龙与地下城》第五版（dnd_ 开头）。"
                                              "开始前用 rules_page 读你那一页。要算、要查、要掷骰都用工具，别自己编数字。")
    if method == "initialize" and not modern:
        wanted = given.get("protocolVersion")
        return {"protocolVersion": wanted if wanted in HANDSHAKE else HANDSHAKE[0], "capabilities": _CAN, "serverInfo": _ABOUT, "instructions": told}
    if method == "ping" and not modern:
        return {}
    if method == "server/discover":
        return {"supportedVersions": [MODERN, *HANDSHAKE], "capabilities": _CAN, "instructions": told, **_LASTS}
    if method == "tools/list":
        return {"tools": [_page(seat), *({"name": tool.name, "description": tool.what, "inputSchema": tool.schema(), "annotations": _HARMLESS}
                                         for tool in _tools(seat))], **(_LASTS if modern else {})}
    if method == "prompts/list":
        return {"prompts": [{"name": name, "description": skill(name).what} for name in pages], **(_LASTS if modern else {})}
    if method == "prompts/get":
        if given.get("name") not in pages:
            raise Wrong(-32602, "Unknown prompt")
        page = skill(given["name"])
        return {"description": page.what, "messages": [{"role": "user", "content": {"type": "text", "text": page.body}}]}
    if method == "tools/call":
        name, arguments = given.get("name"), given.get("arguments") or {}
        if name == _PAGE:
            wanted = seat or (arguments.get("name") if isinstance(arguments, Mapping) else None)
            fine = wanted in NAMES.values()
            text = skill(wanted).body if fine else f"name 只能是 {'、'.join(NAMES.values())}。"
        elif name in {tool.name for tool in _tools(seat)}:
            text, fine = TOOLBOX.use(name, arguments, chair=_place(seat)[1])
        else:
            raise Wrong(-32602, f"Unknown tool: {str(name)[:60]}")
        return {"content": [{"type": "text", "text": text}], "isError": not fine}
    raise Wrong(-32601, "Method not found", status=404)


def serve_lines(heard: BinaryIO, says: BinaryIO, *, seat: str = "") -> None:
    """One message a line, until the other side hangs up."""
    while line := heard.readline(LONGEST_MESSAGE + 1):
        if not line.strip():
            continue
        try:
            answer = reply(json.loads(line), seat=seat).body if len(line) <= LONGEST_MESSAGE else None
        except (ValueError, RecursionError):
            answer = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if answer is not None:
            says.write(json.dumps(answer, ensure_ascii=False).encode("utf-8") + b"\n")
            says.flush()


def standard_streams() -> tuple[BinaryIO, BinaryIO]:
    """Standard input and output. A Windows program without a console has to fetch them itself."""
    if sys.stdin is not None and sys.stdout is not None:
        return sys.stdin.buffer, sys.stdout.buffer
    import ctypes
    import msvcrt
    import os

    handle = ctypes.WinDLL("kernel32").GetStdHandle
    handle.restype = ctypes.c_void_p
    pipes = [handle(which) for which in (-10, -11)]
    if not all(pipes):
        raise OSError("no standard input or output")
    return os.fdopen(msvcrt.open_osfhandle(pipes[0], os.O_RDONLY), "rb"), os.fdopen(msvcrt.open_osfhandle(pipes[1], 0), "wb")
