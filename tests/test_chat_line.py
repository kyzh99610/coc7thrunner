"""The two connectors against small stand-ins for QQ on this computer, and the thread that keeps the line open."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
import json
from threading import Thread
from time import monotonic, sleep
from typing import Any

import httpx
import pytest
from websockets.asyncio.server import serve

from coc_runner.application.auto_table import AutoTableService
from coc_runner.application.chat_runner import ChatConfiguration, ChatRunner
from coc_runner.application.chat_table import Heard, Said
from coc_runner.infrastructure import chat_connectors as lines
from tests.test_auto_table import _open_table
from tests.test_chat_table import Memory, app  # noqa: F401


def _wait(check: Callable[[], Any], seconds: float = 15) -> Any:
    until = monotonic() + seconds
    while not (found := check()):
        assert monotonic() < until, "nothing happened"
        sleep(.02)
    return found


class Desk:
    """A websocket server in a thread: what it was sent, and a way to send something back."""

    def __init__(self, greet: Callable[[Any, "Desk"], Any] | None = None) -> None:
        self.got: list[dict[str, Any]] = []
        self.headers: list[str] = []
        self.lines: list[Any] = []
        self.greet, self.port = greet, 0
        self.loop = asyncio.new_event_loop()
        Thread(target=self._run, daemon=True).start()
        _wait(lambda: self.port)

    def _run(self) -> None:
        async def main() -> None:
            async with serve(self._line, "127.0.0.1", 0) as server:
                self.port = server.sockets[0].getsockname()[1]
                await server.serve_forever()
        try:
            self.loop.run_until_complete(main())
        except (asyncio.CancelledError, RuntimeError):
            pass

    async def _line(self, line: Any) -> None:
        self.headers.append(line.request.headers.get("Authorization", ""))
        self.lines.append(line)
        if self.greet:
            await self.greet(line, self)
        async for raw in line:
            self.got.append(json.loads(raw))

    def send(self, event: dict[str, Any]) -> None:
        asyncio.run_coroutine_threadsafe(self.lines[-1].send(json.dumps(event)), self.loop).result(5)

    def hang_up(self, code: int = 1011) -> None:
        asyncio.run_coroutine_threadsafe(self.lines[-1].close(code), self.loop).result(5)


class QQ:
    """The official service: a token, a gateway, and two addresses that take messages."""

    def __init__(self, *, secret: str = "right") -> None:
        self.secret, self.sent, self.hour = secret, [], 1000.0
        self.desk = Desk(self._greet)

    async def _greet(self, line: Any, desk: Desk) -> None:
        await line.send(json.dumps({"op": 10, "d": {"heartbeat_interval": 45000}}))
        first = json.loads(await line.recv())
        desk.got.append(first)
        await line.send(json.dumps({"op": 0, "s": 1, "t": "RESUMED" if first["op"] == 6 else "READY", "d": {"session_id": "s-1", "user": {}}}))

    def answer(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        if request.url.path == "/app/getAppAccessToken":
            good = body == {"appId": "102", "clientSecret": self.secret}
            return httpx.Response(200, json={"access_token": "T", "expires_in": "7200"} if good else {"code": 100016, "message": "invalid"})
        assert request.headers["Authorization"] == "QQBot T"
        if request.url.path == "/gateway":
            return httpx.Response(200, json={"url": f"ws://127.0.0.1:{self.desk.port}/"})
        self.sent.append((request.url.path, body))
        return httpx.Response(200, json={"id": "m", "timestamp": 1})

    def bot(self, secret: str = "right") -> lines.OfficialBot:
        return lines.OfficialBot("102", secret, client=httpx.AsyncClient(transport=httpx.MockTransport(self.answer)), clock=lambda: self.hour)

    def write(self, text: str, number: int, *, alone: bool = False) -> None:
        self.desk.send({"op": 0, "s": number, "t": "C2C_MESSAGE_CREATE" if alone else "GROUP_AT_MESSAGE_CREATE", "d": {
            "id": f"m-{number}", "content": f" {text} ", "timestamp": "2026-12-31T20:00:00+08:00",
            **({"author": {"user_openid": "U"}} if alone else {"group_openid": "G", "author": {"member_openid": "M", "username": "阿明"}})}})


def _runner(app: Any, connector: Callable[[ChatConfiguration], Any], configuration: ChatConfiguration) -> ChatRunner:  # noqa: F811
    memory = Memory()
    memory.configuration = lambda: configuration
    return ChatRunner(app.app.state.session_service, memory, connector, lines.ChatTrouble, lines.TROUBLE, waits=(.05,))


def test_the_official_bot_from_the_first_line_to_the_opening_scene(app) -> None:  # noqa: F811
    qq = QQ()
    runner = _runner(app, lambda _: qq.bot(), ChatConfiguration(kind="official", app_id="102", secret="right"))
    _, session_id = _open_table(app, "whispering_guesthouse", 2)
    sessions = app.app.state.session_service
    runner.start()
    try:
        _wait(lambda: runner.status.doing == "接上了。")
        identify = qq.desk.got[0]
        assert identify["op"] == 2 and identify["d"]["token"] == "QQBot T" and identify["d"]["intents"] == 1 << 25
        code = runner.table.open_code(session_id)
        qq.write(f"开桌 {code}", 2)
        qq.write(f"开桌 {code}", 2)  # Delivered twice, as the service sometimes does.
        path, body = _wait(lambda: qq.sent and qq.sent[0])
        assert path == "/v2/groups/G/messages" and body["msg_id"] == "m-2" and body["msg_type"] == 0 and body["msg_seq"] == 1
        qq.write("我来 林舟", 3)
        _wait(lambda: any("你是林舟" in body["content"] for _, body in qq.sent))
        assert len(qq.sent) == 2
        now = sessions.repository.get(session_id)
        AutoTableService(sessions).seat(session_id, operator_id=now.keeper_id, keeper=True, seats=[], expected_version=now.state_version)
        AutoTableService(sessions)._open(sessions.repository.get(session_id), None)
        _wait(lambda: any("老式煤气灯" in body["content"] for _, body in qq.sent))
        qq.desk.hang_up()
        _wait(lambda: len(qq.desk.got) > 1 and qq.desk.got[-1]["op"] in {2, 6})
        assert next(got for got in qq.desk.got[1:] if got["op"] in {2, 6}) == {"op": 6, "d": {"token": "QQBot T", "session_id": "s-1", "seq": 3}}
    finally:
        runner.close()
    assert not runner.status.on


def test_answers_wait_when_there_is_no_message_left_to_answer() -> None:
    qq = QQ()
    heard: list[Heard] = []

    async def play() -> None:
        bot = qq.bot()
        await bot._event("GROUP_AT_MESSAGE_CREATE", {"id": "a", "content": "hi", "group_openid": "G", "author": {"member_openid": "M"}}, heard.append, lambda: None)
        assert [await bot.say(Said(f"第{n}句", room="G")) for n in range(7)] == [True] * 5 + [False] * 2, "five answers to one message"
        await bot._event("GROUP_AT_MESSAGE_CREATE", {"id": "b", "content": "还在吗", "group_openid": "G", "author": {"member_openid": "M"}}, heard.append, lambda: None)
        assert qq.sent[-1][1]["content"] == "第5句\n\n第6句" and qq.sent[-1][1]["msg_id"] == "b"
        qq.hour += 3600
        assert not await bot.say(Said("太晚了", room="G"))
        assert await bot.say(Said("x", person="U")) is False, "nobody is written to before they have written"
        await bot._event("C2C_MESSAGE_CREATE", {"id": "c", "content": "线索", "author": {"user_openid": "U"}}, heard.append, lambda: None)
        assert await bot.say(Said("看 https://example.com/a 这里", person="U"))

    asyncio.run(play())
    assert qq.sent[-1] == ("/v2/users/U/messages", {"content": "看 （网址） 这里", "msg_type": 0, "msg_id": "c", "msg_seq": 2})
    assert [(h.room, h.person, h.text) for h in heard] == [("G", "M", "hi"), ("G", "M", "还在吗"), ("", "U", "线索")]


def test_a_wrong_secret_is_said_once_and_not_tried_for_ever(app) -> None:  # noqa: F811
    qq = QQ()
    runner = _runner(app, lambda _: qq.bot("wrong"), ChatConfiguration(kind="official", app_id="102", secret="wrong"))
    runner.start()
    _wait(lambda: runner.status.trouble)
    assert "密钥" in runner.status.doing and "wrong" not in runner.status.doing and not runner.status.on
    runner.close()
    assert "right" not in repr(ChatConfiguration(kind="official", app_id="102", secret="right"))


def test_onebot_hears_what_is_said_to_it_and_answers(app) -> None:  # noqa: F811
    desk = Desk()
    runner = _runner(app, lambda c: lines.OneBot(c.address, c.token, _pause=0), ChatConfiguration(kind="onebot", address=f"ws://127.0.0.1:{desk.port}", token="abc"))
    _, session_id = _open_table(app, "whispering_guesthouse", 2)
    runner.start()
    try:
        _wait(lambda: runner.status.doing == "接上了。")
        assert desk.headers == ["Bearer abc"]
        line = {"post_type": "message", "message_type": "group", "self_id": 9, "group_id": 77, "user_id": 5}
        desk.send({**line, "message_id": 1, "message": "今晚吃什么"})
        desk.send({**line, "message_id": 2, "message": "……好吧"})
        desk.send({**line, "message_id": 3, "message": f"。开桌 {runner.table.open_code(session_id)}"})
        sent = _wait(lambda: desk.got and desk.got[0])
        assert sent["action"] == "send_group_msg" and sent["params"]["group_id"] == 77
        assert "接上了" in sent["params"]["message"][0]["data"]["text"], "small talk between friends is none of our business"
        desk.send({**line, "message_id": 4, "message": [{"type": "at", "data": {"qq": "9"}}, {"type": "text", "data": {"text": " 我来 林舟"}}]})
        _wait(lambda: len(desk.got) > 1)
        desk.send({"post_type": "message", "message_type": "private", "self_id": 9, "user_id": 5, "message_id": 5, "message": "线索"})
        private = _wait(lambda: len(desk.got) > 2 and desk.got[2])
        assert private["action"] == "send_private_msg" and private["params"]["user_id"] == 5
    finally:
        runner.close()


@pytest.mark.parametrize("address", ["ws://192.168.1.5:3001", "http://127.0.0.1:3001", "ws://example.com", "ws://u:p@127.0.0.1:1", "ws://127.0.0.1:1/?access_token=x"])
def test_onebot_is_only_looked_for_on_this_computer(address: str) -> None:
    with pytest.raises(ValueError, match="这台电脑"):
        lines.onebot_address(address)


def test_long_news_is_cut_between_sentences() -> None:
    text = "。".join("一二三四五六七八九" for _ in range(300)) + "。"
    pieces = lines.parts(text)
    assert "".join(pieces) == text and all(len(piece) <= lines.LONGEST and piece.endswith("。") for piece in pieces)
    assert lines.plain_text("[CQ:at,qq=9] 我看&#91;门&#93;[CQ:image,file=a.jpg]", "9") == ("我看[门]", True)
