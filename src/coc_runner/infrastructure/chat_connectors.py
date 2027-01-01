"""Two ways into QQ: the official bot, and a OneBot v11 program that runs on this computer.

Each keeps one connection open, hands every line meant for us to ``hear`` and carries answers back. Neither knows the game.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
import json
import logging
import re
from time import monotonic
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from coc_runner.application.chat_runner import ChatConfiguration
from coc_runner.application.chat_table import Heard, Said

logger = logging.getLogger(__name__)

LONGEST = 1500  # Characters in one message; longer news goes out in parts.
_MOST_BYTES = 1 << 20


class ChatTrouble(Exception):
    """Something the host has to put right. Carries a sentence for the page, never a token."""


class Connector(Protocol):
    one_name: bool

    async def run(self, hear: Callable[[Heard], None], ready: Callable[[], None]) -> None: ...
    async def say(self, said: Said) -> bool: ...


def parts(text: str, longest: int = LONGEST) -> list[str]:
    """Cut between paragraphs where that is possible."""
    out, rest = [], text.strip()
    while len(rest) > longest:
        at = max(rest.rfind("\n", 0, longest), rest.rfind("。", 0, longest) + 1)
        at = at if at > longest // 3 else longest
        out.append(rest[:at].strip())
        rest = rest[at:].strip()
    return [*out, rest] if rest else out


class _Once:
    """The same message is sometimes delivered twice."""

    def __init__(self, most: int = 500) -> None:
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._most = most

    def new(self, key: str) -> bool:
        if not key or key in self._seen:
            return False
        self._seen[key] = None
        while len(self._seen) > self._most:
            self._seen.popitem(last=False)
        return True


# --- the official bot ------------------------------------------------------------------------------------------------

OFFICIAL_API = "https://api.bot.qq.com"
_GROUP_AND_PRIVATE = 1 << 25
_ANSWER_FOR = 55 * 60  # An answer has to come within an hour of the message it answers.
_ANSWERS = {"room": 5, "person": 4}  # So many to one message.


@dataclass(slots=True)
class _Open:
    """A message we may still answer."""
    message: str
    until: float
    used: int = 0


@dataclass(slots=True)
class OfficialBot:
    app_id: str
    secret: str
    api: str = OFFICIAL_API
    client: httpx.AsyncClient | None = None
    clock: Callable[[], float] = monotonic
    one_name: bool = False  # QQ gives one person two names here: one per group, one for private talk.
    _token: str = ""
    _token_until: float = 0
    _open: dict[tuple[str, str], list[_Open]] = field(default_factory=dict)
    _held: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    _once: _Once = field(default_factory=_Once)
    _session: str = ""
    _last: int | None = None

    def _http(self) -> httpx.AsyncClient:
        if self.client is None:
            self.client = httpx.AsyncClient(timeout=15, follow_redirects=False, trust_env=False)
        return self.client

    async def _headers(self) -> dict[str, str]:
        if self._token_until <= self.clock():
            try:
                answer = (await self._http().post(f"{self.api}/app/getAppAccessToken", json={"appId": self.app_id, "clientSecret": self.secret})).json()
            except (httpx.HTTPError, ValueError) as exc:
                raise ConnectionError("连不上 QQ 的服务器。") from exc
            if not isinstance(answer, dict) or not answer.get("access_token"):
                raise ChatTrouble("QQ 不认这个机器人编号或密钥，请到开放平台核对。")
            self._token = str(answer["access_token"])
            self._token_until = self.clock() + max(30, int(answer.get("expires_in") or 7200) - 50)
        return {"Authorization": f"QQBot {self._token}"}

    async def run(self, hear: Callable[[Heard], None], ready: Callable[[], None]) -> None:
        try:
            gate = (await self._http().get(f"{self.api}/gateway", headers=await self._headers())).json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ConnectionError("连不上 QQ 的服务器。") from exc
        url = str(gate.get("url") or "") if isinstance(gate, dict) else ""
        if urlsplit(url).scheme not in {"wss", "ws"}:
            raise ChatTrouble(_official_reason(gate))
        async with connect(url, max_size=_MOST_BYTES, open_timeout=15, proxy=None) as line:
            hello = json.loads(await asyncio.wait_for(line.recv(), 20))
            beat = asyncio.create_task(self._beat(line, float(hello["d"]["heartbeat_interval"]) / 1000))
            try:
                token = (await self._headers())["Authorization"]
                await line.send(json.dumps(
                    {"op": 6, "d": {"token": token, "session_id": self._session, "seq": self._last}} if self._session else
                    {"op": 2, "d": {"token": token, "intents": _GROUP_AND_PRIVATE, "shard": [0, 1], "properties": {}}}))
                async for raw in line:
                    event = json.loads(raw)
                    if isinstance(event.get("s"), int):
                        self._last = event["s"]
                    if event.get("op") == 7:
                        return
                    if event.get("op") == 9:
                        self._session, self._last = "", None
                        return
                    if event.get("op") == 0:
                        await self._event(str(event.get("t")), event.get("d") or {}, hear, ready)
            except ConnectionClosed as exc:
                code = exc.rcvd.code if exc.rcvd else 0
                if code in {4006, 4007, 4903} or 4900 <= code <= 4913:
                    self._session, self._last = "", None
                if code in {4914, 4915}:
                    raise ChatTrouble("QQ 把这个机器人停用了，请到开放平台看看原因。") from exc
                if code in {4013, 4014}:
                    raise ChatTrouble("这个机器人还没有群聊和私聊的权限，请到开放平台申请。") from exc
            finally:
                beat.cancel()

    async def _beat(self, line: Any, seconds: float) -> None:
        while True:
            await asyncio.sleep(max(1.0, seconds * .8))
            await line.send(json.dumps({"op": 1, "d": self._last}))

    async def _event(self, name: str, body: dict[str, Any], hear: Callable[[Heard], None], ready: Callable[[], None]) -> None:
        if name in {"READY", "RESUMED"}:
            self._session = str(body.get("session_id") or self._session)
            ready()
            return
        if name not in {"GROUP_AT_MESSAGE_CREATE", "C2C_MESSAGE_CREATE"} or not self._once.new(str(body.get("id") or "")):
            return
        author, text = body.get("author") or {}, str(body.get("content") or "").strip()
        room = str(body.get("group_openid") or "") if name.startswith("GROUP") else ""
        person = str(author.get("member_openid" if room else "user_openid") or "")
        if not person or len(room) > 120 or len(person) > 120:
            return
        where = ("room", room) if room else ("person", person)
        self._open[where] = [*self._open.get(where, []), _Open(str(body["id"]), self.clock() + _ANSWER_FOR)][-20:]
        for late in self._held.pop(where, []):
            await self._send(where, late)
        hear(Heard(person=person, text=text, room=room))

    async def say(self, said: Said) -> bool:
        where = ("room", said.room) if said.room else ("person", said.person)
        sent = [await self._send(where, piece) for piece in parts(_no_links(said.text))]
        return all(sent)

    async def _send(self, where: tuple[str, str], text: str) -> bool:
        """An answer to the latest message that still takes one; otherwise it waits until somebody writes again."""
        ready = [m for m in self._open.get(where, []) if m.until > self.clock() and m.used < _ANSWERS[where[0]]]
        if not ready:
            # One held message is enough: everything that piled up goes out together.
            self._held[where] = ["\n\n".join([*self._held.get(where, []), text])[-LONGEST:]]
            return False
        message = ready[-1]
        message.used += 1
        path = f"/v2/{'groups' if where[0] == 'room' else 'users'}/{where[1]}/messages"
        try:
            answer = await self._http().post(self.api + path, headers=await self._headers(), json={
                "content": text, "msg_type": 0, "msg_id": message.message, "msg_seq": message.used})
            body = answer.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ConnectionError("连不上 QQ 的服务器。") from exc
        if answer.status_code >= 400 or (isinstance(body, dict) and body.get("err_code")):
            logger.warning("QQ refused a message: %s", body.get("err_code") if isinstance(body, dict) else answer.status_code)
            return False
        return True


def _official_reason(body: Any) -> str:
    code = str((body.get("err_code") or body.get("code") or "") if isinstance(body, dict) else "")
    if code in {"40023002", "40023003"}:
        return "QQ 不收这台电脑的请求。请到开放平台，把这台电脑的公网地址加进 IP 白名单。"
    return "QQ 没让这个机器人上线，请到开放平台看看它的状态。"


def _no_links(text: str) -> str:
    """Messages with an address in them are refused as a whole."""
    return re.sub(r"(?i)\b(?:https?://|www\.)\S+", "（网址）", text)


# --- OneBot v11 ------------------------------------------------------------------------------------------------------

def onebot_address(value: str) -> str:
    """Only a program on this computer: it is signed in to somebody's account."""
    try:
        url = urlsplit(value.strip())
        good = url.scheme == "ws" and url.hostname in {"127.0.0.1", "localhost", "::1"} and not url.username and not url.password and not url.fragment
        good = good and not url.query and (url.port is None or 1 <= url.port <= 65535)
    except ValueError:
        good = False
    if not good:
        raise ValueError("地址要像 ws://127.0.0.1:3001 这样，而且只能是这台电脑。")
    return value.strip().rstrip("/")


@dataclass(slots=True)
class OneBot:
    address: str
    token: str = ""
    one_name: bool = True
    _line: Any = None
    _once: _Once = field(default_factory=_Once)
    _pause: float = .4  # An account that answers in bursts looks like a machine.

    async def run(self, hear: Callable[[Heard], None], ready: Callable[[], None]) -> None:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        async with connect(onebot_address(self.address), additional_headers=headers, max_size=_MOST_BYTES, open_timeout=10, proxy=None) as line:
            self._line = line
            ready()
            try:
                async for raw in line:
                    event = json.loads(raw)
                    if isinstance(event, dict) and event.get("post_type") == "message" and (heard := self._heard(event)):
                        hear(heard)
                    elif isinstance(event, dict) and event.get("retcode") in {1401, 1403}:
                        raise ChatTrouble("协议端不认这个口令，请核对。")
            except ConnectionClosed as exc:
                if exc.rcvd and exc.rcvd.code in {1008, 4001, 4003}:
                    raise ChatTrouble("协议端不认这个口令，请核对。") from exc
            finally:
                self._line = None

    def _heard(self, event: dict[str, Any]) -> Heard | None:
        """In a group only what is said to us: with an @, or after a full stop like the dice bots have it."""
        me, person = str(event.get("self_id") or ""), str(event.get("user_id") or "")
        text, called = plain_text(event.get("message"), me)
        grouped = event.get("message_type") == "group"
        if person in {"", me} or not text or not self._once.new(f"{event.get('group_id')}/{person}/{event.get('message_id')}"):
            return None
        if grouped and not called:
            if not re.match(r"[。.](?![。.\s])", text):
                return None
            text = text[1:]
        return Heard(person=person, text=text, room=str(event.get("group_id") or "") if grouped else "")

    async def say(self, said: Said) -> bool:
        for piece in parts(said.text):
            if self._line is None:
                return False
            target = {"group_id": _number(said.room)} if said.room else {"user_id": _number(said.person)}
            await self._line.send(json.dumps({
                "action": "send_group_msg" if said.room else "send_private_msg",
                "params": {**target, "message": [{"type": "text", "data": {"text": piece}}]}}, ensure_ascii=False))
            await asyncio.sleep(self._pause)
        return True


def _number(value: str) -> int | str:
    return int(value) if value.isascii() and value.isdecimal() else value


def plain_text(message: Any, me: str) -> tuple[str, bool]:
    """The words of a message, and whether it was addressed to us. Both spellings of OneBot are understood."""
    if isinstance(message, str):
        called = f"[CQ:at,qq={me}" in message
        bare = re.sub(r"\[CQ:[^\]]*\]", " ", message)
        for code, sign in (("&#91;", "["), ("&#93;", "]"), ("&#44;", ","), ("&amp;", "&")):
            bare = bare.replace(code, sign)
        return bare.strip(), called
    words, called = [], False
    for part in message if isinstance(message, Sequence) else ():
        data = part.get("data") if isinstance(part, dict) else None
        if not isinstance(data, dict):
            continue
        if part.get("type") == "text":
            words.append(str(data.get("text") or ""))
        called = called or (part.get("type") == "at" and str(data.get("qq")) == me)
    return "".join(words).strip(), called


def chat_connector(chosen: ChatConfiguration) -> Connector:
    return OfficialBot(chosen.app_id, chosen.secret) if chosen.kind == "official" else OneBot(chosen.address, chosen.token)


TROUBLE = (ConnectionError, OSError, WebSocketException, TimeoutError, ValueError, KeyError)
