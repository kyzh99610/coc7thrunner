"""A table played from a group chat. No chat service is involved: lines go in, lines come out."""
from __future__ import annotations

from collections.abc import Iterator
from random import Random
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.auto_table import WAITING, AutoTableService, Kind
from coc_runner.application.chat_table import HELP, WRONG_CODES, ChatMemory, ChatTable, Heard, Said, known_clues
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.config import Settings
from coc_runner.domain.models import SessionStatus, VisibilityScope
from coc_runner.main import create_app
from tests.test_auto_table import StandIn, _open_table

GROUP, LIN, JIANG, STRANGER = "group-1", "member-lin", "member-jiang", "member-nobody"


class Memory:
    def __init__(self) -> None:
        self.saved = ChatMemory().model_dump_json()

    def load(self) -> ChatMemory:
        return ChatMemory.model_validate_json(self.saved)

    def save(self, memory: ChatMemory) -> None:
        self.saved = memory.model_dump_json()


@pytest.fixture
def app(tmp_path) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'chat.db').as_posix()}"))) as client:
        yield client


class Table:
    """Two people in a group and a stand-in model as the Keeper."""

    def __init__(self, app: TestClient, seed: int = 3, **more: Any) -> None:
        self.llm = LocalLLMService(StandIn(seed), enabled=True)
        _, self.id = _open_table(app, "whispering_guesthouse", 2)
        self.sessions = app.app.state.session_service
        self.auto, self.memory = AutoTableService(self.sessions), Memory()
        self.auto.seat(self.id, operator_id=self.now.keeper_id, keeper=True, seats=[], expected_version=self.now.state_version)
        self.chat = ChatTable(self.sessions, self.memory, **more)

    @property
    def now(self) -> Any:
        return self.sessions.repository.get(self.id)

    def says(self, person: str, text: str, *, alone: bool = False) -> list[Said]:
        return self.chat.hear(Heard(person=person, text=text, room="" if alone else GROUP))

    def sit_down(self) -> None:
        assert "接上了" in self.says(LIN, f"开桌 {self.chat.open_code(self.id)}")[0].text
        assert "你是林舟" in self.says(LIN, "我来 林舟")[0].text
        assert "你是江宁" in self.says(JIANG, "我来江宁")[0].text

    def keeper(self) -> Kind:
        """The AI Keeper goes on until somebody else has to do something."""
        for _ in range(60):
            if (step := self.auto.advance(self.id, self.llm)).kind in WAITING:
                return step.kind
        raise AssertionError("the Keeper never stopped")


def test_a_group_plays_a_whole_story_without_opening_a_page(app) -> None:
    table, dice = Table(app), Random(5)
    table.sit_down()
    table.keeper()
    heard = [said for said in table.chat.news()]
    assert heard and all(said.room == GROUP for said in heard) and "老式煤气灯" in heard[0].text
    for turn in range(400):
        if table.now.status == SessionStatus.COMPLETED:
            break
        for person in (LIN, JIANG):
            answer = table.says(person, f"我换个地方看看，第 {turn} 次，顺手翻翻{dice.randrange(999)}号柜子。")
            if answer and "掷" in answer[0].text:
                assert all("没有" not in said.text for said in table.says(person, "掷"))
            elif answer:
                table.says(person, "就这样")
        table.keeper()
        heard += table.chat.news()
    assert table.now.status == SessionStatus.COMPLETED
    story = "\n".join(said.text for said in heard)
    assert "林舟：" in story and "请掷骰" in story, "the group reads the rolls and is told when to throw"
    assert "我换个地方看看" not in story, "nobody is told again what they have just written themselves"
    assert all(title in story and text in story for title, text in known_clues(table.now, table.now.participants[0].actor_id).items())
    assert table.says(LIN, "我再看看")[0].text == "这局已经讲完了。"


def test_what_only_one_of_them_may_know_never_reaches_the_group(app) -> None:
    table = Table(app)
    table.sit_down()
    table.keeper()
    table.chat.news()
    assert "不知道你是谁" in table.says("private-lin", "线索", alone=True)[0].text
    asked = table.says("private-lin", "我来 林舟", alone=True)
    assert [said.room for said in asked] == ["", GROUP]
    assert table.says(JIANG, "是我") == [] == table.says(STRANGER, "是我"), "only the one in that chair can say so"
    assert table.memory.load().rooms[GROUP].chairs[table.now.participants[0].actor_id].alone == ""
    agreed = table.says(LIN, "是我")
    assert {(said.room, said.person) for said in agreed} == {(GROUP, ""), ("", "private-lin")}

    secret = "我趁没人注意，把账本最后一页撕下来藏进袖子。"
    assert table.says("private-lin", secret, alone=True) == [Said("记下了，只有主持人看得到。", person="private-lin")]
    action = next(action for action in table.now.authoritative_actions if action.text == secret)
    assert action.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE
    for _ in range(6):
        for person, alone in (("private-lin", True), (JIANG, False)):
            table.says(person, "掷", alone=alone)
            table.says(person, "就这样", alone=alone)
        if table.keeper() != Kind.PLAYERS:
            break
        for said in table.chat.news():
            assert "账本最后一页" not in said.text
            if said.room:
                private = [e.text for e in table.now.timeline if e.visibility_scope != VisibilityScope.PUBLIC]
                assert not any(text in said.text for text in private), "private lines stay private"


def test_a_group_needs_the_code_from_the_hosts_page(app) -> None:
    table = Table(app)
    code = table.chat.open_code(table.id)
    wrong = "111111" if code != "111111" else "222222"
    assert "还没有接上" in table.says(LIN, "大家好")[0].text
    for _ in range(WRONG_CODES):
        assert "不对" in table.says(LIN, f"开桌 {wrong}")[0].text
    assert "过半小时" in table.says(LIN, f"开桌 {code}")[0].text, "guessing stops"
    assert "接上了" in table.chat.hear(Heard(person=LIN, text=f"开桌{code}", room="group-2"))[0].text
    assert "不对" in table.chat.hear(Heard(person=LIN, text=f"开桌 {code}", room="group-3"))[0].text, "one code, one group"
    table.chat.leave(table.id)
    assert table.chat.room_of(table.id) is None


def test_chairs_have_one_owner(app) -> None:
    table = Table(app)
    table.sit_down()
    assert "有人了" in table.says(STRANGER, "我来 林舟")[0].text
    assert "没有叫这个名字" in table.says(STRANGER, "我来 张三")[0].text
    assert "都有人了" in table.says(STRANGER, "我砸开地窖")[0].text
    assert "有人了" in table.says(LIN, "我来 江宁")[0].text
    assert table.says(LIN, "帮助")[0].text == HELP
    assert "空出来了" in table.says(LIN, "离座")[0].text
    assert "你是林舟" in table.says(STRANGER, "我来 林舟")[0].text
    assert "空出来了" in table.says(JIANG, "离座")[0].text
    assert "你已经是林舟" in table.says(STRANGER, "我来 江宁")[0].text
    again = ChatTable(table.sessions, table.memory)
    assert again.hear(Heard(person=STRANGER, text="帮助", room=GROUP))[0].text == HELP, "remembered after a restart"


def test_where_names_are_the_same_everywhere_nobody_has_to_say_it_twice(app) -> None:
    table = Table(app, one_name=True)
    table.sit_down()
    table.keeper()
    assert "没有线索" in table.says(LIN, "线索", alone=True)[0].text
    assert "别人的" in table.says(JIANG, "我来 林舟", alone=True)[0].text
