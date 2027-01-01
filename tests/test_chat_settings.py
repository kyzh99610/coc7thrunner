"""The host's page for playing in a QQ group."""
from __future__ import annotations

from collections.abc import Iterator
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.chat_runner import ChatConfiguration
from coc_runner.application.chat_table import Heard
from coc_runner.config import Settings
from coc_runner.main import create_app
from tests.table import Seat
from tests.test_auto_table import _open_table


@pytest.fixture
def app(tmp_path) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'chat.db').as_posix()}"))) as client:
        yield client


def test_nothing_is_connected_until_the_host_says_so(app) -> None:
    host = Seat(app, "主持人")
    page = host.open("/app/chat")
    assert "现在没有接" in page.said and "经过腾讯的服务器" in page.said and "开桌" not in page.said
    assert app.app.state.chat._thread is None and not app.app.state.chat.status.on


def test_the_host_picks_a_way_in_gets_a_code_and_lets_go_again(app) -> None:
    host = Seat(app, "主持人")
    _, session_id = _open_table(app, "whispering_guesthouse", 2)
    chat = app.app.state.chat
    host.open("/app/chat")
    page = host.press("/app/chat", button="connect", having=["address"], address="ws://127.0.0.1:9", token="sesame")
    assert "自己装的协议端" in page.said and "sesame" not in page.html
    assert chat.store.configuration() == ChatConfiguration(kind="onebot", address="ws://127.0.0.1:9", token="sesame")
    code = re.search(r"开桌 (\d{6})", page.said)
    assert code and "接上了" in chat.table.hear(Heard(person="5", text=f"开桌 {code[1]}", room="77"))[0].text
    chat.table.hear(Heard(person="5", text="我来 林舟", room="77"))
    assert "坐下的人物：林舟" in host.open("/app/chat").said
    page = host.press("/app/chat", button="leave", having=["session_id"])
    assert chat.table.room_of(session_id) is None and re.search(r"开桌 \d{6}", page.said)
    page = host.press("/app/chat", button="connect", having=["address"], address="ws://127.0.0.1:10", token="")
    assert chat.store.configuration().token == "sesame", "left empty, the old one stays"
    page = host.press("/app/chat", button="off")
    assert "现在没有接" in page.said and not chat.status.on and chat.store.configuration().kind == "off"


def test_mistakes_are_named_and_nothing_secret_comes_back(app) -> None:
    host = Seat(app, "主持人")
    host.open("/app/chat")
    page = host.press("/app/chat", button="connect", having=["address"], address="ws://192.168.1.7:3001", expected=(400,))
    assert "只能是这台电脑" in page.said
    page = host.press("/app/chat", button="connect", having=["app_id"], app_id="102", secret="", expected=(400,))
    assert "请填机器人编号和密钥" in page.said
    page = host.press("/app/chat", button="connect", having=["app_id"], app_id="102", secret="有汉字", expected=(400,))
    assert "不能有空格或汉字" in page.said and "有汉字" not in page.html.replace("不能有空格或汉字", "")
    assert app.app.state.chat.store.configuration().kind == "off"
